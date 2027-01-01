"""Experiment 28. Recover a missing request from the write and residual bits."""
import csv
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).parent
MASK = 2**32 - 1


def layout(delta, observed, width):
    """Return forced value and free positions for x XOR (x + delta)."""
    carry = fixed = 0
    free = []
    for i in range(width):
        d = delta >> i & 1
        if (observed >> i & 1) != d ^ carry:
            raise ValueError("impossible disk observation")
        if d == carry or i == width - 1:
            free.append(i)
        else:
            carry = (observed ^ delta) >> (i + 1) & 1
            fixed |= carry << i
    return fixed, free


def encode(x, free):
    return sum((x >> bit & 1) << i for i, bit in enumerate(free))


def decode(fixed, free, code):
    if not 0 <= code < 1 << len(free):
        raise ValueError("invalid residual")
    return fixed | sum((code >> i & 1) << bit for i, bit in enumerate(free))


def exhaustive():
    count = 0
    for width in range(1, 9):
        size = 1 << width
        for delta in range(size):
            groups = [set() for _ in range(size)]
            for x in range(size):
                groups[x ^ ((x + delta) % size)].add(x)
                count += 1
            for obs, group in enumerate(groups):
                try:
                    fixed, free = layout(delta, obs, width)
                except ValueError:
                    assert not group
                    continue
                assert {decode(fixed, free, i) for i in range(1 << len(free))} == group
                assert all(decode(fixed, free, encode(x, free)) == x for x in group)
    print("exhaustive_pairs", count, file=sys.stderr)


def rot(x, n):
    n %= 32
    return ((x << n) | (x >> (32 - n))) & MASK


def sector(word):
    return struct.pack("<128I", *(rot(word, j) ^ j for j in range(128)))


def replay(reference):
    rows = list(csv.DictReader((ROOT / "results.csv").read_text().splitlines()))
    assert len(rows) == 101
    previous = cursor = offset = 0
    counts = []
    print("generation,observation,residual_bits,residual_hex,alternate_input")
    for g, row in enumerate(rows[:100], 1):
        assert g == int(row["generation"]) and cursor == int(row["sector"])
        cmd = int(row["cmd"])
        assert cmd in (0, 1)
        x = int(row["input"], 16)
        stream = int(row["stream"], 16)
        n = 10 * g
        total = n * (2001 - n) // 2
        assert total == int(row["r2"])
        base = g * 0x01010101 ^ total
        before = rot(previous, 5)
        delta = g - 1
        images = []
        for j in range(cmd + 1):
            salt = ((cursor + j) % 8 * 0x9e3779b9) & MASK
            image = sector(base ^ stream ^ x ^ salt)
            if reference is not None:
                assert reference[offset:offset + 512] == image
            offset += 512
            images.append((salt, image))
        salt, first = images[0]
        obs = struct.unpack_from("<I", first)[0] ^ salt ^ base ^ before
        fixed, free = layout(delta, obs, 32)
        code = encode(x, free)
        recovered = decode(fixed, free, code)
        assert recovered == x and before ^ ((recovered + delta) & MASK) == stream
        # Toggle the always-free high bit. All bytes agree, the report differs.
        other = decode(fixed, free, code ^ (1 << (len(free) - 1)))
        changed = before ^ ((other + delta) & MASK)
        assert changed != stream
        for salt, image in images:
            assert sector(base ^ changed ^ other ^ salt) == image
        print(f"{g},{obs:08x},{len(free)},{code:x},{other:08x}")
        counts.append(len(free))
        previous, cursor = stream, (cursor + 1 + cmd) % 8
        assert cursor == int(row["next"])
    assert reference is None or offset == len(reference)
    print("bytes", offset, "range", min(counts), max(counts), "total_bits", sum(counts),
          "same_disk_different_stream", len(counts), file=sys.stderr)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("checks require assertions")
    exhaustive()
    replay(Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else None)
