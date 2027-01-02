#!/usr/bin/env python3
"""Replay a raw Experiment 48 TSV trace without importing the VM drivers.

    python3 future/audit.py trace.tsv [--sha256 HEX]

Each LF-terminated ASCII row contains guest, command and reply separated by
tabs. Both guests start inactive. Counts for each operation exclude failures,
which are counted separately. The hash covers the original bytes.
"""
import argparse
from bisect import bisect_right
from collections import Counter
from hashlib import sha256
from itertools import accumulate
from pathlib import Path
import re


MASK = (1 << 32) - 1
PROFILES = ('full', 'low', 'fold', 'parity', 'stop', 'match')
PERIOD = {1: 32, 2: 16, 3: 1, 4: 0}
HALT = 101
CUTS = range(1, HALT)
OPS = ('reset', 'install', 'step', 'export')


def size(p, g):
    if p in PERIOD:
        return 1 << min(PERIOD[p], HALT-g)
    return min(g+1, 8) << 32


# Exclusive end of each generation's interval, preceded by zero.
BOUNDS = [list(accumulate((size(p, g) for g in CUTS), initial=0))
          for p in range(len(PROFILES))]


def arithmetic():
    # Prefix sum of 1000, 999, ... via the closed form at term i.
    history = 0
    table = [(0, 0)]
    for i in range(1, 1001):
        total = i*(2001-i)//2
        history ^= total
        if i % 10 == 0:
            table.append((total, history))
    table.append(table[-1])  # the halt request performs no arithmetic
    return table


SUMS = arithmetic()


def encode(p, g, c, s):
    if p in (0, 5):
        local = ((c-g) % 8 << 32) | s
    elif p == 3:
        local = bin(s).count('1') % 2
    else:
        # Fold opposite positions first, then read at the rotation offsets.
        width = min(PERIOD[p], HALT-g)
        bits = s if p != 2 else s ^ (s >> 16)
        modulus = 16 if p == 2 else 32
        local = sum(((bits >> ((-5*(j+1)) % modulus)) & 1) << j
                    for j in range(width))
    return BOUNDS[p][g-1] + local


def decode(p, k):
    g = bisect_right(BOUNDS[p], k)
    if g not in CUTS:
        return None
    local = k - BOUNDS[p][g-1]
    c = g % 8
    if p in (0, 5):
        c = (c + (local >> 32)) % 8
        s = local & MASK
    elif p == 3:
        s = local << 31
    else:
        # Any representative suffices. For folded pairs put every set bit
        # in the lower half. Unobserved coordinates may be cleared.
        modulus = 16 if p == 2 else 32
        s = sum(1 << ((-5*(j+1)) % modulus)
                for j in range(local.bit_length()) if (local >> j) & 1)
    state = (p, g, c, s)
    if encode(*state) != k:
        raise ArithmeticError('inconsistent label reconstruction')
    return state


def step(state, x, b):
    p, g, c, s = state
    rotated = ((s & ((1 << 27)-1)) << 5) + (s >> 27)
    s = rotated ^ ((x+g) & MASK)
    c = (c + 1 + b) % 8
    g += 1
    halt = int(g == HALT)
    if p == 0:
        machine = (4003, 6, 1, 0) if halt else (40*g, 4, 0, 1001-10*g)
        fields = (g, *machine, 1, *SUMS[g], s, c)
    elif p == 4:
        fields = (halt,)
    else:
        view = {1: s & 1, 2: (s ^ (s >> 16)) & 1,
                3: bin(s).count('1') % 2, 5: int(s == 1 << c)}
        fields = (halt, view[p])
    reply = 'R' + ''.join(f' {v:08x}' for v in fields)
    return (None if halt else (p, g, c, s)), reply


def predict(state, cmd):
    op = cmd[:1]
    if len(cmd) != {'0': 2, '1': 18, '2': 10}.get(op, 1):
        raise ValueError('wrong command width')
    if re.fullmatch('[0-9a-f]+', cmd):
        if op in ('0', '1'):
            p = int(cmd[1], 16)
            if p < len(PROFILES):
                if op == '0':
                    return (p, 0, 0, 0), 'OK'
                restored = decode(p, int(cmd[2:], 16))
                if restored is not None:
                    return restored, 'OK'
        elif state is not None:
            if op == '2' and cmd[-1] in '01':
                return step(state, int(cmd[1:9], 16), int(cmd[-1]))
            if op == '3' and state[1] in CUTS:
                k = encode(*state)
                return None, f'K {k >> 32:08x} {k & MASK:08x}'
    return None, 'INVALID'


def audit(path, expected_sha=None):
    state = dict.fromkeys('TL')
    coverage = {(who, p): set() for who in state for p in range(len(PROFILES))}
    counts = Counter()
    digest = sha256()
    with path.open('rb') as trace:
        for n, raw in enumerate(trace, 1):
            digest.update(raw)
            if not raw.endswith(b'\n') or b'\r' in raw or raw.count(b'\t') != 2:
                raise ValueError(f'row {n}: invalid TSV framing')
            who, cmd, observed = raw[:-1].decode('ascii').split('\t')
            if who not in state:
                raise ValueError(f'row {n}: unknown guest {who!r}')
            prior = state[who]
            try:
                state[who], reply = predict(prior, cmd)
            except ValueError as exc:
                raise ValueError(f'row {n}: {exc}') from exc
            if observed != reply:
                raise ValueError(f'row {n} {who} {cmd!r}: expected {reply!r}, got {observed!r}')
            if reply == 'INVALID':
                counts['invalid'] += 1
            else:
                counts[OPS[int(cmd[0])]] += 1
                if cmd == '3':
                    coverage[who, prior[0]].add(prior[1])
    fingerprint = digest.hexdigest()
    if expected_sha is not None and fingerprint != expected_sha.lower():
        raise ValueError(f'SHA-256 mismatch, observed {fingerprint}')
    for (who, p), seen in coverage.items():
        missing = sorted(set(CUTS) - seen)
        if missing:
            raise ValueError(f'{who} {PROFILES[p]} missing exports for {missing}')
    if not counts['invalid']:
        raise ValueError('missing invalid-command controls')
    print('Trace SHA-256', fingerprint)
    print('Rows', sum(counts.values()), ' '.join(f'{k}={counts[k]}' for k in (*OPS, 'invalid')))
    print('Verified all replies and exports at cuts 1..100 for both guests and all six profiles.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--sha256', help='expected SHA-256 of the original trace')
    args = parser.parse_args()
    try:
        audit(args.trace, args.sha256)
    except (OSError, ValueError) as err:
        parser.exit(1, f'audit failed: {err}\n')


if __name__ == '__main__':
    main()
