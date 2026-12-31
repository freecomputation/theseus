"""Build the two read-only root images in the current build directory."""
from pathlib import Path
import struct


def image(name):
    page = bytearray(4096)
    page[:8] = b"TROOT001"
    files = (
        (b"sbin/init", 128, Path(f"{name}-init.bin").read_bytes()),
        (b"etc/os-release", 512, f"ID={name}\n".encode("ascii")),
    )
    for i, (path, offset, data) in enumerate(files):
        if not 1 <= len(data) <= 384:
            raise ValueError(f"{name} {path!r} must occupy 1 to 384 bytes")
        struct.pack_into("<24sII", page, 8 + i * 32, path, offset, len(data))
        page[offset:offset + len(data)] = data
    return bytes(page)


if __name__ == "__main__":
    for name in ("alpha", "beta"):
        Path(f"{name}.root").write_bytes(image(name))
