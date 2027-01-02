#!/usr/bin/env python3
"""Independent checks for Experiment 48. Python 3.9+, standard library only.

Compare observability over GF(2) with exact future equivalence on small
exchange machines. Reports follow requests and include the last (halt) step.
No guest code, generated tables, simulator or saved records are imported.
"""
from collections import Counter
from itertools import product

PROFILES = ('full', 'low', 'fold', 'parity', 'stop')


def require(test, detail):
    if not test:
        raise AssertionError(detail)


def parity(s):
    return bin(s).count('1') % 2


def bases(n, horizon):
    """Independent GF(2) row bases, indexed by remaining requests and view.

    Apply the common-input difference dynamics to every unit stream.
    Read off a row per observed binary linear form. Full also sees the
    cursor, handled separately. Stop depends only on the generation.
    """
    units = [1 << i for i in range(n)]
    masks = dict(full=units[:], low=[1], fold=[1 | (1 << (n//2))],
                 parity=[(1 << n)-1], stop=[])
    rows = {p: {} for p in PROFILES}
    result = {}
    for t in range(1, horizon+1):
        for _ in range(5):
            units = [((x << 1) & ((1 << n)-1)) | (x >> (n-1)) for x in units]
        for p, basis in rows.items():
            for mask in masks[p]:
                row = sum(parity(x & mask) << i for i, x in enumerate(units))
                while row:
                    pivot = row.bit_length()-1
                    if pivot not in basis:
                        basis[pivot] = row
                        break
                    row ^= basis[pivot]
            result[t, p] = tuple(basis.values())
    return result


def counts(n, end, rows):
    """Check all cuts against the formulas, counting the reachable cursors."""
    cursors = {0}
    total = Counter()
    cap = dict(full=n, low=n, fold=n//2, parity=1, stop=0)
    for g in range(1, end):
        cursors = {(c+d) % 8 for c in cursors for d in (1, 2)}
        require(len(cursors) == min(g+1, 8), ('cursor', g))
        for p in PROFILES:
            rank = len(rows[end-g, p])
            expected = n if p == 'full' else min(end-g, cap[p])
            require(rank == expected, ('rank', n, g, p, rank))
            total[p] += (1 << rank) * (len(cursors) if p == 'full' else 1)
    return total


def exhaustive(n, end):
    """Construct every reachable state and refine backward with every input.

    Equal signatures mean equal replies AND equal successor classes for
    every request. Intern signatures globally within each profile, without
    giving the decoder a generation. Compare both directions with the
    predicted partition, not just the number of classes.
    """
    inputs = list(product(range(1 << n), (0, 1)))
    rotate = {}
    for s in range(1 << n):
        bits = format(s, f'0{n}b')
        rotate[s] = int(bits[5 % n:] + bits[:5 % n], 2)

    def successors(g, state):
        s, c = state
        return [(rotate[s] ^ ((x+g) % (1 << n)), (c+1+b) % 8) for x, b in inputs]

    layers = [{(0, 0)}]
    for g in range(end):
        layers.append({q for state in layers[g] for q in successors(g, state)})
        require(len(layers[-1]) == (1 << n)*min(g+2, 8), ('reach', n, g))
    rows = bases(n, end-1)
    predicted = counts(n, end, rows)
    for p in PROFILES:
        signatures = {}
        mapping = {}
        child = dict.fromkeys(layers[end], 0)
        for g in range(end-1, 0, -1):
            tokens = {}
            for (s, c), label in child.items():
                reply = dict(full=(g+1, s, c), low=s % 2,
                             fold=(s % 2 + (s >> (n//2)) % 2) % 2,
                             parity=parity(s), stop=None)[p]
                tokens[s, c] = (g+1 == end, reply, label)
            current = {}
            for state in layers[g]:
                sig = tuple(tokens[q] for q in successors(g, state))
                code = signatures.setdefault(sig, len(signatures)+1)
                current[state] = code
                s, c = state
                key = (g, c if p == 'full' else None,
                       tuple(parity(s & row) for row in rows[end-g, p]))
                require(mapping.setdefault(key, code) == code, ('split', n, p, g))
            child = current
        require(len(signatures) == len(mapping) == predicted[p], ('merge', n, p))
    states = sum(map(len, layers[1:-1]))
    print(f'{n}-bit model, halt {end}: {states} live states, '
          f'{states*len(inputs)} live transitions per profile, all partitions match.')


def delayed():
    """Actual paired stream transitions. The final request must be observed."""
    mask = (1 << 32)-1
    for p, depth in [('low', 32), ('fold', 16)]:
        for steps in (depth, depth-1):
            a, b = 0, 1
            diverge = []
            for k, g in enumerate(range(101-steps, 101), 1):
                x = (mask-2*g) & mask
                def advance(s):
                    return (((s << 5) | (s >> 27)) ^ (x+g)) & mask
                a, b = advance(a), advance(b)
                d = a ^ b
                if (d if p == 'low' else d ^ (d >> 16)) & 1:
                    diverge.append(k)
            require(diverge == ([depth] if steps == depth else []), (p, steps))
        print(f'{p}: stream 0 vs 1 first differs at step {depth} from g={101-depth}; '
              f'no difference through halt from g={102-depth}.')


def match_check():
    """One-bit nonlinear view, 8 stream bits and 8 reachable cursor values.

    Exhaust all requests at g=7. Record the unique successful x for each
    command bit b. The pair of x values is the whole one-step truth table.
    These inputs represent alternative futures, not two consecutive probes.
    """
    g = 7
    tables = set()
    for s, c in product(range(256), range(8)):
        rotated = ((s << 5) | (s >> 3)) & 255
        hits = []
        for b in (0, 1):
            matches = [x for x in range(256)
                       if rotated ^ ((x+g) % 256) == 1 << ((c+1+b) % 8)]
            require(len(matches) == 1, ('match', s, c, b))
            hits.append(matches[0])
        tables.add(tuple(hits))
    require(len(tables) == 2048, 'match collision')
    print('8-bit match at g=7: 2048 distinct one-step tables, 1048576 transitions.')


def main():
    print('Host verification only. Post-request reports, including halt.')
    print('Linear stream views and cursor checks: ' + ', '.join(PROFILES))
    for n in (2, 4, 6):
        exhaustive(n, 12)
    delayed()
    total = counts(32, 101, bases(32, 100))
    print('32-bit model, 100 live cuts, generation unavailable to receiver:')
    for p in PROFILES:
        k = total[p]
        print(f'{p}: {k} classes, {(k-1).bit_length()} fixed bits.')
    match_check()


if __name__ == '__main__':
    main()
