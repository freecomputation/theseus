"""Run a trusted Linux -> theseus -> NetBSD boot chain in one disposable VM."""
import argparse
from contextlib import ExitStack
import base64
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time

NETBSD = "dab2ca37f505ecb3a4834a7eeab3f7c98c0c02021fdd92193bc8c99d4b370a0e"
DISK = 4 << 20


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def program(n):
    check(type(n) is int and 1000 <= n <= 4096, "workload size")
    return struct.pack(">HH", 0x0100, n) + bytes.fromhex(
        "01010001 02020000 04030200 03000100 05000002 07000000")


def source(nonce):
    return b"".join(sha256(nonce+struct.pack(">I", i)).digest() for i in range(2048))


def prepare(d, n, native=False, tcp=False, *, build_log=None):
    binary = Path(os.environ["NETBSD_KERNEL"]).read_bytes()
    check(sha256(binary).hexdigest() == NETBSD, "use the pinned NetBSD 11.1 GENERIC kernel")
    image = bytearray(24 << 20)
    for i in range(2):
        kind, _, off, _, addr, size, mem, _ = struct.unpack_from("<II6Q", binary, 64+i*56)
        check(kind == 1 and 2 << 20 <= addr and addr+mem <= 26 << 20 and size <= mem,
              "invalid segment")
        image[addr-(2<<20):addr-(2<<20)+size] = binary[off:off+size]
    (d/"linux").mkdir()
    (d/"linux"/"netbsd.raw").write_bytes(image)
    (d/"program").write_bytes(program(n))
    (d/"nonce").write_bytes(os.urandom(16))
    if tcp:
        (d/"linux"/"tcp").touch()
    if native:
        data = source((d/"nonce").read_bytes())
        (d/"netbsd").mkdir()
        (d/"linux"/"chunk").write_bytes(data[:32768])
        (d/"netbsd"/"chunk").write_bytes(data[32768:])
    subprocess.run(["sh", "bridge/build.sh", d], check=True, stdout=build_log, stderr=build_log)


def boot(d, n, fault, *, progress=None):
    if fault:
        (d/"linux"/"corrupt").touch()
        subprocess.run(["sh", "-ec", 'find . -print | "$BUSYBOX" cpio -o -H newc > ../initrd'],
                       cwd=d/"linux", check=True)
    nonce = (d/"nonce").read_bytes()
    disk = d/"disk"
    disk.write_bytes((b"BRIDGE00"+nonce).ljust(DISK, b"\0"))
    linux = Path(os.environ["KERNEL"]).resolve()
    cmd = [os.environ.get("QEMU", "qemu-system-x86_64"), "-accel", "tcg", "-cpu", "max",
           "-m", "512", "-smp", "1", "-no-reboot", "-nic", "none", "-monitor", "none",
           "-display", "none", "-serial", "stdio", "-kernel", linux, "-append",
           "console=ttyS0 noapic nolapic quiet panic=-1 random.trust_cpu=on theseus.disposable=bridge",
           "-initrd", d/"initrd", "-drive", f"file={disk},format=raw,if=ide,index=0",
           "-device", "usb-ehci,id=ehci",
           "-drive", f"file={d/'root.img'},format=raw,if=none,id=stick,snapshot=on",
           "-device", "usb-storage,bus=ehci.0,drive=stick"]
    console = d/"console"
    peer = None
    with ExitStack() as stack:
        log = stack.enter_context(console.open("wb"))
        fds = ()
        if (d/"linux"/"tcp").exists():
            from .peer import Peer
            peer = Peer(stack,d)
            fds = (peer.fd,)
            cmd += ["-chardev", f"socket,id=line,fd={peer.fd}", "-serial", "chardev:line"]
        vm = subprocess.Popen(cmd, pass_fds=fds, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            if progress:
                progress(f"server qemu pid {vm.pid}", peer)
            limit = time.monotonic()+300
            seen = 0
            while True:
                output = console.read_text(errors="replace")
                lines = output.split("\n")[:-1]
                for line in lines[seen:]:
                    if peer and line.startswith("bridge-cksum linux "):
                        peer.begin()
                    if line.startswith("bridge-") or "NetBSD 11.1 (GENERIC)" in line:
                        if progress:
                            progress(line, peer)
                        else:
                            print(line[:84], flush=True)
                seen = len(lines)
                check(vm.poll() is None and time.monotonic() < limit, output[-1600:])
                check(not any(x in output for x in ["panic:", "--db_more--", "db{0}"]),
                      output[-1600:])
                if any(s.startswith(("bridge-pass", "bridge-fail")) for s in lines):
                    if peer:
                        check("bridge-pass" in output, output[-1300:])
                        peer_data = peer.finish()
                    break
                time.sleep(.1)
        finally:
            vm.kill()
            vm.wait()
    raw = disk.read_bytes()
    native = (d/"linux"/"chunk").exists()
    limit = 512 + ((512 << 10) if native and not fault else 0)
    check(len(raw) == DISK and raw[limit:] == bytes(DISK-limit), "unexpected disk write")
    frame = base64.b64encode(gzip.compress(raw[512:limit], mtime=0)).decode() if limit > 512 else ""
    data = dict(initial=n, nonce=nonce.hex(), fault=fault, frame=frame,
                linux=sha256(linux.read_bytes()).hexdigest(), netbsd=NETBSD,
                theseus=sha256((d/"linux"/"theseus.bin").read_bytes()).hexdigest(),
                serial=lines, sector=raw[:512].hex())
    if peer:
        data["peer"] = peer_data
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--initial", type=int, default=1000)
    parser.add_argument("--native", action="store_true", help="carry a suspended amd64 cksum frame too")
    parser.add_argument("--tcp", action="store_true", help="one Linux peer socket across both changes")
    parser.add_argument("--save", type=Path, help="new file for the positive capture")
    parser.add_argument("--reject", type=Path, help="also run a bad checkpoint and save to a new file")
    opt = parser.parse_args()
    if opt.tcp and (not opt.native or opt.reject):
        parser.error("--tcp requires --native and cannot be combined with --reject")
    from .verify import verify, controls
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        prepare(root, opt.initial, opt.native, opt.tcp)
        for fault, path in [(False, opt.save), (True, opt.reject)]:
            if fault and not path:
                break
            result = boot(root, opt.initial, fault)
            print(verify(result))
            print(controls(result))
            if path:
                with path.open("x") as f:
                    json.dump(result, f, indent=2)
                    f.write("\n")


if __name__ == "__main__":
    main()
