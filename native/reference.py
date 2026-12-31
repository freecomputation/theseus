"""Run the same unmodified ELF in an isolated Linux VM. No guest disk or NIC."""
import argparse
import base64
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zlib

from .fixture import source


INIT = """#!/busybox sh
set -eu
/busybox mount -t devtmpfs devtmpfs /dev
echo linux-reference "$(/busybox uname -r)"
/busybox sha256sum /zpipe.elf /native.input
/zpipe.elf </native.input >/compressed
/zpipe.elf -d </compressed >/restored
/busybox cmp /native.input /restored
echo begin-stream
/busybox base64 /compressed
echo end-stream
echo linux-pass
/busybox poweroff -f
"""


REFERENCE_ELF = "87b97e9142ae5305f20d788df87050f4f20835f5f8b28af65c407bf943462180"


def check_filter(lines, elf_sha=None):
    """Compare the native markers to a separately built Linux ELF and zlib."""
    if elf_sha is None:
        elf_sha = REFERENCE_ELF
    if not re.fullmatch("[0-9a-f]{64}",elf_sha):
        raise ValueError("invalid ELF hash")
    data = source()
    output = zlib.compress(data)
    expected = [
        f"native-start elf {elf_sha} input {sha256(data).hexdigest()}",
        f"native-exit bytes {len(output)} sha256 {sha256(output).hexdigest()}",
    ]
    if [s for s in lines if s.startswith(("native-start","native-exit"))] != expected:
        raise ValueError("native filter transcript mismatch")
    return expected


def replay():
    for name,release in (("linux.log","107"), ("linux-117.log","117")):
        lines = Path(__file__).with_name(name).read_text().splitlines()
        if (len(lines)!=4 or lines[0]!=f"linux-reference 6.12.{release}+deb13-cloud-amd64"
                or lines[-1]!="linux-pass compression, decompression and full byte comparison"):
            raise ValueError("incomplete reference")
        start, end = check_filter(lines)
        for altered in ([start.replace("elf ","elf 0"),end], [start.replace("input ","input 0"),end],
                        [start,end.replace("bytes ","bytes 9")], [start,end+"0"],
                        [start,start,end], [end,start], [start]):
            try:
                check_filter(altered)
            except ValueError:
                continue
            raise RuntimeError("accepted altered native reference")
        print(name, "verified, rejected seven altered transcripts")


def run(build, work):
    guest = work / "root"
    guest.mkdir()
    (guest/"dev").mkdir()
    shutil.copy(os.environ["BUSYBOX"],guest/"busybox")
    for name in ("zpipe.elf","native.input"):
        shutil.copy(build/name,guest/name)
    (guest/"init").write_text(INIT)
    (guest/"init").chmod(0o755)
    archive = work / "initrd"
    files = b".\ndev\nbusybox\ninit\nzpipe.elf\nnative.input\n"
    with archive.open("wb") as f:
        subprocess.run(["./busybox","cpio","-o","-H","newc"],cwd=guest,
                       input=files,stdout=f,check=True)
    proc = subprocess.run([os.environ.get("QEMU","qemu-system-x86_64"),
                           "-accel","tcg","-cpu","max","-m","192","-display","none",
                           "-monitor","none","-nic","none","-no-reboot","-serial","stdio",
                           "-kernel",os.environ["KERNEL"],"-initrd",archive,
                           "-append","console=ttyS0 quiet panic=-1"],
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,timeout=180,check=True)
    trace = proc.stdout.decode(errors="replace").replace("\r","")
    header, _, tail = trace.partition("begin-stream\n")
    body, _, end = tail.partition("end-stream\n")
    if not end.startswith("linux-pass\n"):
        raise ValueError(f"linux guest failed: {trace[-1000:]}")
    stream = base64.b64decode(body.replace("\n",""),validate=True)
    data = source()
    elf = sha256((build/"zpipe.elf").read_bytes()).hexdigest()
    operand = sha256(data).hexdigest()
    version = re.search(r"^linux-reference (\S+)$",header,re.M)
    if (not version or f"{elf}  /zpipe.elf\n" not in header or
            f"{operand}  /native.input\n" not in header or
            zlib.decompress(stream)!=data or stream!=zlib.compress(data)):
        raise ValueError(f"linux reference mismatch: {header[-600:]} {len(stream)}")
    print("linux-reference", version[1])
    print("native-start elf",elf,"input",operand)
    print("native-exit bytes",len(stream),"sha256",sha256(stream).hexdigest())
    print("linux-pass compression, decompression and full byte comparison")
    return stream


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build",type=Path,help="reuse a local, trusted native/build.sh output directory")
    parser.add_argument("--check",action="store_true",help="only verify the recorded Linux runs")
    options = parser.parse_args()
    if options.check:
        replay()
        raise SystemExit
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        d = options.build or work
        if not options.build:
            subprocess.run(["sh","native/build.sh",work],check=True)
        run(d,work)
