"""Show a live, verified native + CCM + TCP trial on a plain terminal."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from bridge.run import prepare, boot
from bridge.verify import verify, controls


class Console:
    """Summarize the server UART and the independent client's receipt log."""

    def __call__(self, line, peer):
        fields = line.split()
        tag, role = fields[:2]
        if tag == "server" or tag == "bridge-fail":
            print(line)
        elif tag == "bridge-release":
            self.kernel = " ".join(fields[1:])
        elif tag == "bridge-state":
            steps, pc = struct.unpack_from(">QI", bytes.fromhex(fields[2]), 56)
            if role == "received":
                print(f"{self.kernel}   restored ccm at step {steps}  pc={pc}")
            elif role != "netbsd":
                mode = " ring 3" if role == "theseus" else ""
                print(f"{self.kernel}{mode}   ccm steps={steps}  pc={pc}")
        elif tag == "bridge-cksum":
            if role == "linux":
                print(f"  cksum paused  {fields[2]}  {fields[3][:23]}")
            elif role == "theseus":
                print(f"  cksum frame carried  sha256={fields[2].split('=')[1][:16]}")
            else:
                print(f"  cksum resumed  checksum={fields[2]}  bytes={fields[3]}")
        elif tag == "bridge-wire":
            port, snd, rcv, number = struct.unpack_from(">HIIB", bytes.fromhex(fields[2]), 8)
            # The client logs a receipt before sending the challenge in this checkpoint.
            rows = (peer.root/"client").read_text().splitlines()
            report = next(r for r in rows if r.startswith(f"witness-rx {number} {role} "))
            print(f"  peer rx {number}  {report.split()[3][:12]}  port={port}  "
                  f"snd.nxt={snd}  rcv.nxt={rcv}")
        elif tag == "bridge-linux":
            print("linux kexec -> theseus   software kernel restart")
        elif tag == "bridge-theseus":
            print("theseus -> netbsd")
        elif tag == "bridge-pass":
            print("  ccm halted ", *fields[1:])


def main(path=Path("build/bridge.json")):
    if path.exists():
        raise SystemExit(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as log:
        root = Path(tmp)
        print("building linux, theseus and netbsd images   ccm n=1000 + native cksum + tcp")
        try:
            prepare(root, 1000, native=True, tcp=True, build_log=log)
        except subprocess.CalledProcessError:
            log.seek(0)
            sys.stderr.write(log.read().decode(errors="replace"))
            raise
        data = boot(root, 1000, False, progress=Console())
        print("tcp ", data["peer"]["client"][-2].removeprefix("witness-wire "))
        verify(data)
        result = controls(data)
        with path.open("x") as out:
            json.dump(data, out, indent=2)
            out.write("\n")
        print(f"verified one tcp stream   {result}   {path}")


if __name__ == "__main__":
    main()
