"""Check the terminal session against its two independent sets of VM evidence."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import struct

from bridge.verify import verify, controls
from capstone.film import screens
from capstone.verify import replay
from relay.verify import check
from .swap import Display


def inspect(root):
    path = root/"theseus.cast"
    frames = list(screens(path))
    check(len(frames)>10, "missing PTY output")
    text = "".join(json.loads(line)[2] for line in path.read_text().splitlines()[1:])
    segments = text.replace("\r\n","\n").split("\x1b[H\x1b[2J\x1b[3J")
    check(len(segments)==3, "terminal boundaries")
    first, second, closing = segments
    check("time python3 -u -m demo.bridge\n" in first and
          "time python3 -u -m demo.swap\n" in second, "demo commands")
    check(Path("demo/quote.txt").read_text() in closing, "missing quotation")
    for section in (first,second):
        check(len(re.findall(r"^(client|server) qemu pid [0-9]+$",section,re.M))==2,
              "missing VM process information")

    data = json.loads((root/"bridge.json").read_text())
    print(verify(data))
    check(controls(data) in first, "altered control count")
    lines = data["serial"]
    for i,role in enumerate(("linux","theseus","netbsd"),1):
        block = next(line.split()[2] for line in lines if line.startswith(f"bridge-wire {role} "))
        port, snd, rcv = struct.unpack_from(">HII", bytes.fromhex(block), 8)
        report = next(row.split()[3] for row in data["peer"]["client"]
                      if row.startswith(f"witness-rx {i} {role} "))
        check(f"peer rx {i}  {report[:12]}  port={port}  snd.nxt={snd}  rcv.nxt={rcv}" in first,
              "wrong terminal receipt")
    result = next(x.split() for x in lines if x.startswith("bridge-cksum netbsd "))
    check(f"checksum={result[2]}  bytes={result[3]}" in first, "wrong checksum")
    check(next(x[12:] for x in lines if x.startswith("bridge-pass ")) in first, "wrong ccm result")

    swap = root/"swap"
    replay(swap, payload=True)
    obs = json.loads((swap/"observer.json").read_text())
    states = json.loads((swap/"native.json").read_text())
    log = (swap/"host.log").read_text().splitlines()
    display = Display()
    with redirect_stdout(StringIO()) as output:
        for i, sample in enumerate(obs["samples"]):
            display(sample,log,states["frames"][:i])
    check(output.getvalue() in second, "terminal swap rows or rollbacks differ")
    check(f"{len(states['frames'])} swaps" in second and
          f"{states['compared_bytes']} bytes match linux" in second and
          f"{len(states['prefixes'])} partial outputs verified" in second and
          f"{len(obs['samples'])} reports" in second and
          f"{sum(p[2]=='drop' for p in obs['packets'])} packet losses recovered" in second,
          "terminal totals differ")
    print("verified recorded receipt prefixes, tcp cursors, checksum, swap rows, totals and quote")


if __name__ == "__main__":
    inspect(Path("demo/results"))
