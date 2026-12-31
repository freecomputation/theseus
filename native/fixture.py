"""Generate deterministic incompressible input and an independent expected result."""
from hashlib import sha256
from pathlib import Path
import struct
import zlib


def source():
    v = 0x34567891
    out = bytearray()
    for _ in range(32768):
        v ^= (v << 13) & 0xffffffff
        v ^= v >> 17
        v ^= (v << 5) & 0xffffffff
        out += struct.pack("<I", v)
    return bytes(out)


if __name__ == "__main__":
    binary = Path("zpipe.elf").read_bytes()
    data = source()
    output = zlib.compress(data)
    if len(binary) > 0x1f000 or len(output) > 0x30000:
        raise ValueError("native image exceeds available storage")
    Path("native.input").write_bytes(data)
    manifest = struct.pack("<II",len(binary),len(output))
    for name,blob in (("elf", binary), ("input", data), ("output", output)):
        manifest += sha256(blob).digest()
        print("native", name, len(blob), sha256(blob).hexdigest())
    Path("native.meta").write_bytes(manifest)
