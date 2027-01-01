"""Generate the width sweep and audit the three packed traces (Python 3.10+)."""
import csv
import random
from pathlib import Path

ROOT = Path(__file__).parent


def options(d):
    # A witness per (outgoing carry, observed low-bit population).
    states = {(0, 0): 0}
    for i in range(31):
        following = {}
        for (carry, count), x in states.items():
            for bit in (0, 1):
                total = (d >> i & 1) + carry + bit
                key = (total >> 1, count + ((total & 1) ^ bit))
                following.setdefault(key, x | bit << i)
        states = following
    return {32 - count: x for (_, count), x in states.items()}


def sweep():
    rng = random.Random(30)
    for d, width in enumerate([32, *range(1, 31), 30, 31] + [16] * 66 + [18]):
        x = options(d)[width]
        forced = (x ^ (x + d)) & 0x7fffffff
        # Randomize only free positions, preserving the observation.
        yield x ^ (rng.getrandbits(32) & ~forced)


def audit():
    rows = list(csv.DictReader((ROOT / "live.csv").read_text().splitlines()))
    out = ["trace,generation,request,start_bit,width,end_bit,bytes_used"]
    for name in ("reference", "stress", "sweep"):
        words = list(sweep()) if name == "sweep" else [
            int(r["request"], 16) for r in rows if r["trace"] == name
        ]
        assert len(words) == 100
        pos = 0
        widths = set()
        offsets = set()
        for d, x in enumerate(words):
            width = 32 - ((x ^ (x + d)) & 0x7fffffff).bit_count()
            end = pos + width
            out.append(f"{name},{d+1},{x:08x},{pos},{width},{end},{(end+7)//8}")
            widths.add(width)
            offsets.add(pos % 8)
            pos = end
        assert len(offsets) == 8
        if name == "sweep":
            assert len(widths) == 32 and pos % 8 == 0
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(audit(), end="")
