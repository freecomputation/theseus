"""Run the integrated payload experiment with a compact live terminal view."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from capstone.run import build, record
from capstone.verify import replay
from native.reference import run as linux
from relay.verify import check


class Display:
    def __init__(self):
        self.previous = None
        self.header = False

    def __call__(self, sample, lines, frames):
        # The first observation is the boot kernel. Each later one follows
        # inspection of the retiring slot and the frozen native registers.
        _, generation, kernel, *_, retired, elapsed = sample
        origin, self.previous = self.previous, kernel
        if generation == 1:
            print(f"started {kernel}   waiting for the linux peer on tcp port 9070")
            return
        swap, _, encoded = frames[-1]
        check(swap == generation - 1, "sample epoch")
        for line in lines:
            if line.startswith(f"rollback {swap} "):
                event = next(s for s in lines if s.startswith(f"reject {swap} "))
                print(f"{line}   rejected candidate on vector {event.split()[-1]}")
        if swap % 10:
            return
        if not self.header:
            print(" elapsed  swap  kernel       port    saved pc  out/in   output  old slot")
            self.header = True
        state = bytes.fromhex(encoded)
        port = struct.unpack_from("<H", state, 116)[0]
        tx, rx = struct.unpack_from("<II", state, 252)
        pc = struct.unpack_from("<I", state, 400)[0]
        written = struct.unpack_from("<I", state, 424)[0]
        check(retired == sha256(bytes(131072)).hexdigest(), "old slot still occupied")
        transition = f"{origin}>{kernel}"
        print(f"{elapsed/1e6:7.3f}s  {swap:4}  {transition:11} {port:5}  {pc:#010x}"
              f"  {tx:3}/{rx:<2}  {written:7}  zero")


def verify(path):
    native = json.loads((path/"native.json").read_text())
    print("replaying saved state, packet trace and fault checks")
    with redirect_stdout(StringIO()):
        replay(path, native["elf"], payload=True)
    host = (path/"host.log").read_text().splitlines()
    peer = (path/"peer.log").read_text().splitlines()
    obs = json.loads((path/"observer.json").read_text())
    steps = next(line.split()[3] for line in reversed(host) if line.startswith("tasks "))
    rollbacks = sum(line.startswith("rollback ") for line in host)
    resets = obs["qmp_events"].count("RESET")
    reports = sum(line.startswith("flight-rx ") for line in peer)
    wire = next(line for line in peer if line.startswith("witness-wire "))
    counts = dict(field.split("=") for field in wire.split()[1:])
    losses = sum(row[2] == "drop" for row in obs["packets"])
    print(f"verified {len(native['frames'])} swaps   {rollbacks} rollbacks   "
          f"{resets} vm resets   {steps} ccm steps")
    print(f"tcp   {reports} reports   {counts['syn']} handshake   {counts['fin']} fin   "
          f"{counts['rst']} rst   {losses} packet losses recovered")
    print(f"zpipe   {native['compared_bytes']} bytes match linux   "
          f"{len(native['prefixes'])} partial outputs verified")
    print(f"evidence saved in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path, default=Path("build/swap"),
                        help="new directory for the complete evidence")
    path = parser.parse_args().save
    if path.exists():
        parser.error(f"{path} already exists, choose another directory with --save")
    print("theseus   building two i386 kernels, zpipe and the linux tcp peer")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        build(root, payload=True, quiet=True)
        print("booting the linux reference vm and running zpipe")
        with tempfile.TemporaryDirectory() as ref, redirect_stdout(StringIO()) as log:
            expected = linux(root, Path(ref))
        print(f"{log.getvalue().splitlines()[0]}   {len(expected)} compressed bytes")
        print("booting the linux peer and the theseus server in separate vms")
        record(root, path, expected, payload=True, progress=Display())
    verify(path)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        for output in (exc.stdout, exc.stderr):
            if output:
                print(output.decode(errors="replace").rstrip())
        raise
