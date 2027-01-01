"""Finite checks for the limiting statements in continuum.md. No floats."""
from math import isqrt


def width(n, d, x):
    return n - ((x ^ (x + d)) & ((1 << (n - 1)) - 1)).bit_count()


def check_fibers():
    pairs = 0
    for n in range(1, 10):
        mask = (1 << n) - 1
        seen = set()
        for d in range(1 << n):
            counts = {}
            for x in range(1 << n):
                y = (x ^ (x + d)) & mask
                counts[y] = counts.get(y, 0) + 1
                pairs += 1
            for y, size in counts.items():
                k = n - (y & (mask >> 1)).bit_count()
                assert size == 1 << k
                seen.add(k)
        assert seen == set(range(1, n + 1))
    print("exhaustive_pairs", pairs)


def check_prefixes():
    # floor(m / sqrt(2)) computed by integer square root.
    rates = [
        ("zero", lambda m: 0),
        ("third", lambda m: m // 3),
        ("inverse_sqrt_two", lambda m: isqrt(m * m // 2)),
        ("one", lambda m: m),
    ]
    print("target,n,k,bytes,tail")
    for name, floor in rates:
        d = 0
        for n in range(1, 4097):
            m = n - 1
            if m:
                d |= (1 - (floor(m) - floor(m - 1))) << (m - 1)
            k = width(n, d, 0)
            assert k == 1 + floor(m)
            if n in (8, 32, 256, 4096):
                print(f"{name},{n},{k},{(k + 7) // 8},{-k % 8}")
        # Independent 32-bit observations at d=0 and d=1.
        total = 0
        for j in range(1, 4097):
            high = floor(j) - floor(j - 1)
            total += width(32, 1 - high, 0x7fffffff)
            assert total == j + 31 * floor(j)
            assert 0 <= 8 * ((total + 7) // 8) - total <= 7


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("run with assertions enabled")
    check_fibers()
    check_prefixes()
