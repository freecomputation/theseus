"""Independent stdin-only reference cases for two pinned base utilities."""
from pathlib import Path
import os
import struct
import subprocess


TAGS = {"wc":b"STOCKWC1","cksum":b"STOCKCK1"}
PINS = {line.split()[1]: bytes.fromhex(line.split()[0])
        for line in Path("stock/fixtures.sha256").read_text().splitlines()}


def data_for(name, sizes):
    if name=="wc":
        letters = b"abc def\tghi\njkl mnopqrstuvxyz"
        table = bytes(letters[i%len(letters)] for i in range(256))
        return [b"A"+os.urandom(n-2).translate(table)+b"Z" for n in sizes]
    return [os.urandom(n) for n in sizes]


def expected_for(name, data):
    if name=="wc":
        return (" %7d %7d %7d\n"%(data.count(b"\n"),len(data.split()),len(data))).encode()
    return subprocess.check_output(["cksum"], input=data)


def check_trace(name, image):
    # The profile maps the verified executable immediately below the arena.
    base = int(Path(f"build/{name}/linux.base").read_text(),16)
    sp = struct.unpack_from("<Q",image,8)[0]
    if not base+(128<<10) <= sp < base+len(image) or sp%16!=8:
        raise RuntimeError("invalid stack position")
    start, end = ((0x1000,0x1ece) if name=="wc" else (0x2000,0x587e))
    origin = base-(0x3000 if name=="wc" else 0x8000)
    words = struct.iter_unpack("<Q",image[sp-base:])
    if not any(origin+start<=v<origin+end for v, in words):
        raise RuntimeError("no utility code address on live stack")
