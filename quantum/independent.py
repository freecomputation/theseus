#!/usr/bin/env python3
"""Independent audit of the blind relay. Run beside theseus_qubit.py, Python 3.9+.

    python3 independent.py
    python3 independent.py --all-qasm

Checks circuit outputs, classical reachable sets, zero-error distinguishability
and noise controls. No network, quantum backend, sampling or third-party modules.
The QASM reader only implements the subset emitted by the companion program.
"""
import argparse
import cmath
import io
import re
from collections import Counter
from contextlib import redirect_stdout
from fractions import Fraction
from itertools import combinations, product
from math import cos, isclose, pi, sin, sqrt

import theseus_qubit as subject


def check(condition, error):
    if not condition:
        raise AssertionError(error)


def near(a, b):
    check(isclose(a, b, rel_tol=0, abs_tol=3e-12), (a, b))


def effects(d):
    """Build the group on integers from the commands, independent of matrices."""
    identity = tuple(range(1 << d))
    head = 1 << (d - 1)
    swap = head | (head >> 1)

    def move(x, op):
        if op == 'R':
            return (x >> 1) | (head * (x & 1))
        if op == 'S':
            return x ^ swap if (x & swap) in (head, head >> 1) else x
        return x ^ head

    result = {identity: ''}
    queue = [identity]
    for old in queue:
        for op in 'RSF':
            new = tuple(move(x, op) for x in old)
            if new not in result:
                queue.append(new)
                result[new] = result[old] + op
    check(len(result) == (8 if d == 2 else 48), 'RSF coverage')
    return result


def zero_error(group, d):
    """Certify a complete graph of distinguishable inputs.

    Fix a common future. A query on which two words differ must distinguish
    their messages with certainty. Its POVM pulled back through all remaining
    channels has eigenvalue 1 on one support and 0 on the other. Thus the two
    supports are orthogonal, even for mixed messages. All pairs require 2**d
    mutually orthogonal states. An orthogonal word basis suffices because every
    update permutes this basis. Shared coins can be fixed since the list of
    positive-probability inputs at each finite horizon is finite.
    """
    size = 1 << d
    pairs = list(combinations(range(size), 2))
    for g in group:
        check(set(g) == set(range(size)), 'update is not bijective')
        for a, b in pairs:
            check(any((g[a] ^ g[b]) & (1 << j) for j in range(d)), (a, b))
    print(f'd={d}: {len(pairs)} pairs separated for all {len(group)} effects. '
          f'Zero-error dimension = {size} ({d} bits or qubits).')


def hull(points):
    """Exact signed-permutation symmetric hull certificate, integer arithmetic.

    Find an axis radius a and cube radius b. Verify all 14 proposed corners
    actually occur. After sorting absolute coordinates x>=y>=z, points with
    x<=b are inside the cube. Otherwise, a mixture of (a,0,0) and the cube
    suffices if y <= b*(a-x)/(a-b). This checks both inclusions.
    """
    a = max(max(map(abs, v)) for v in points)
    b, rem = divmod(max(sum(map(abs, v)) for v in points), 3)
    check(rem == 0 and a > b > 0, 'unexpected integer hull')
    vertices = set(product((-b, b), repeat=3))
    vertices.update(tuple(s if i == j else 0 for i in range(3))
                    for j in range(3) for s in (-a, a))
    check(vertices <= points, 'missing extremum')
    for v in points:
        x, y, z = sorted(map(abs, v), reverse=True)
        check(x <= b or y * (a - b) <= b * (a - x), ('beyond hull', v))
    return vertices, b


def classical(group, horizon=8):
    """Compute the optimum over all one-bit strategies via exact polytopes.

    Conditional on the coins, a binary relay can repeat, negate, or send a
    constant. Constants have zero correlation with the fair updated word.
    For each input vertex, parallel and antiparallel image segments combine
    into one segment. Enumerating their endpoints therefore suffices. The map
    at fixed relay table is linear, so it suffices to map the vertices.
    """
    signs = [tuple(1 - 2 * ((x >> k) & 1) for k in (2, 1, 0)) for x in range(8)]
    points = {tuple(sum(s * t for s, t in zip(encoder, col)) for col in zip(*signs))
              for encoder in product((-1, 1), repeat=8)}
    # For each output index, recover its source and sign using differences.
    maps = []
    for g in group:
        maps.append([(next(i for i, bit in enumerate((4, 2, 1))
                           if (g[bit] ^ g[0]) & mask), -1 if g[0] & mask else 1)
                     for mask in (4, 2, 1)])
    denominator = 8
    scores = []
    for n in range(horizon + 1):
        vertices, b = hull(points)
        # Maximal decoder gain is max ||v||_1 / 6 = (3b/denominator)/6.
        p = Fraction(1, 2) + Fraction(b, 2 * denominator)
        expected = Fraction(1, 2) + Fraction(1, (6 if n % 2 else 4) * 3**(n // 2))
        check(p == expected, (n, p, expected))
        scores.append(p)
        if n == horizon:
            break
        points = set()
        for vertex in vertices:
            axes = Counter()
            for mapping in maps:
                v = tuple(vertex[j] * s for j, s in mapping)
                axes[max(v, tuple(-u for u in v))] += 1
            check(len(axes) in (3, 4), 'unidentified orbit')
            for choices in product((-1, 1), repeat=len(axes)):
                points.add(tuple(sum(s * count * v[k]
                                     for s, (v, count) in zip(choices, axes.items()))
                                 for k in range(3)))
        denominator *= len(maps)
    print(f'Exact one-bit optima for r=0..{horizon}:', ', '.join(map(str, scores)))
    return scores


def exported_probability(export, args, want, blocks):
    """Parse actual emitted instructions. Simulate amplitudes in written order."""
    stream = io.StringIO()
    with redirect_stdout(stream):
        export(*args)
    lines = stream.getvalue().splitlines()
    check(lines[:4] == ['OPENQASM 2.0;', 'include "qelib1.inc";',
                        'qreg q[1];', 'creg c[1];'], 'QASM preamble')
    check(lines[-1] == 'measure q[0] -> c[0];', 'QASM measurement')
    check(lines.count('barrier q;') == blocks, 'QASM stage boundaries')
    a, b = 1+0j, 0j
    for line in lines[4:-1]:
        if line == 'barrier q;':
            continue
        if line == 'h q[0];':
            a, b = (a+b)/sqrt(2), (a-b)/sqrt(2)
        elif line == 's q[0];':
            b *= 1j
        elif line == 'x q[0];':
            a, b = b, a
        else:
            match = re.fullmatch(r'r([yz])\((-?\d+(?:\.\d+)?)(\*pi/4)?\) q\[0\];', line)
            check(match, ('unsupported instruction', line))
            ang = float(match[2]) * (pi/4 if match[3] else 1) / 2
            if match[1] == 'y':
                a, b = a*cos(ang) - b*sin(ang), a*sin(ang) + b*cos(ang)
            else:
                a, b = a*cmath.exp(-1j*ang), b*cmath.exp(1j*ang)
    near(abs(a)**2 + abs(b)**2, 1)
    return abs((a, b)[want])**2


def square(group):
    ideal = (1 + 1/sqrt(2))/2
    total = 0
    for x, j, g in product(range(4), range(2), group):
        args = (f'{x:02b}', group[g], j)
        p = exported_probability(subject.qasm, args, (g[x] >> (1-j)) & 1, 2)
        near(p, ideal)
        total += p if j == 0 else .5
    near(total / 64, .5 + 1/(4*sqrt(2)))
    print(f'64 square QASM circuits: {ideal:.6%}, final Z dephasing {total/64:.6%}.')


# Pull observables back through gates by U^dagger P U. A signed number
# denotes a Pauli observable in order 1=Z, 2=X, 3=Y.
ADJOINT = {'H': (2, 1, -3), 'S': (1, -3, 2)}


def pull(axis, gates):
    for gate in reversed(gates):
        axis = (1 if axis > 0 else -1) * ADJOINT[gate][abs(axis)-1]
    return axis


def bit_prediction(x, g, h):
    """Fixed population-optimal bit rule, with updates as integer tables.

    The sender sends the majority. Relay 1 flips it iff g flips output 0.
    Relay 2 flips it iff h flips the destination of input 0. The reader
    repeats the bit. No party needs another party's private input.
    """
    majority = int(bin(x).count('1') >= 2)
    flip_first = int(bool(g[0] & 4))
    destination = h[4] ^ h[0]
    check(destination in (1, 2, 4), 'invalid signed permutation')
    flip_second = int(bool(h[0] & destination))
    return majority ^ flip_first ^ flip_second


def circuit_audit(group, all_qasm):
    histogram = Counter()
    checked = 0
    cases = 0
    bit_wins = 0
    by_sign = Counter()
    # The emitted plan must respect which local information is available.
    fixed = {}
    for i, (g, u) in enumerate(group.items()):
        for k, (h, v) in enumerate(group.items()):
            for x, j in product(range(8), range(3)):
                args = (f'{x:03b}', j, [u, v])
                theta, phi, stages, read = subject.chain_plan(*args)
                check(len(stages) == 2, 'wrong relay count')
                for key, val in (((0, x), (theta, phi)), ((1, u), stages[0]),
                                 ((2, v), stages[1]), ((3, j), read)):
                    check(fixed.setdefault(key, val) == val, ('nonlocal plan', args))
                init = cos(theta), sin(theta)*cos(phi), sin(theta)*sin(phi)
                final = pull(1, read)
                mid = pull(final, stages[1])
                start = pull(mid, stages[0])
                check(final == j+1, 'wrong readout')
                want = (h[g[x]] >> (2-j)) & 1
                bit_wins += bit_prediction(x, g, h) == want
                bias = (1-2*want) * (1 if start > 0 else -1) * init[abs(start)-1]
                # For the cube the sign can be wrong only on the intermediate
                # Y axis. There the parity of both corrections matters.
                parity = sum(t.count('S') + t.count('F') for t in (u, v)) % 2
                sign = -1 if abs(mid) == 3 and parity else 1
                near(bias, sign / sqrt(3))
                by_sign[sign] += 1
                histogram[abs(start), abs(mid), final, sign] += 1
                if all_qasm or k == (17*i+5) % 48:
                    p = exported_probability(subject.chain_qasm, args, want, 3)
                    near(p, (1+bias)/2)
                    checked += 1
                cases += 1
    check(cases == 55296 and checked == (cases if all_qasm else 1152), 'coverage')
    # At each triplet of physical axes, exactly 2048 trials. On middle Y
    # only, half have negative sign, so this contribution averages to zero.
    for a, b, c in product((1, 2, 3), repeat=3):
        n = 1024 if b == 3 else 0
        check(histogram[a, b, c, -1] == n and histogram[a, b, c, 1] == 2048-n,
              ('unexpected paths', a, b, c))
    print(f'{cases:,} two-relay plans, {checked:,} three-index QASM exports, '
          '27 axis paths and stage-local dependencies verified.')
    check(Fraction(bit_wins, cases) == Fraction(7, 12), 'classical rule')
    check(by_sign == {1: 46080, -1: 9216}, 'conditional scores')
    print(f'Fixed classical rule over the uniform game: {bit_wins:,}/{cases:,}.')
    print('Fixed ideal circuit, success probabilities by input (not shot counts):')
    for sign in (1, -1):
        print(f'  {by_sign[sign]:,} cases at {(1+sign/sqrt(3))/2:.6%}')
    # Same word and query. Swapping the first two zeros leaves the target
    # unchanged. Its proper rotation reverses the third (Y) component.
    ops = {word: op for op, word in group.items()}
    for second, sign in [('', 1), ('S', -1)]:
        g, h = ops[''], ops[second]
        check(h[g[0]] == 0 and bit_prediction(0, g, h) == 0, '000 witness')
        p = exported_probability(subject.chain_qasm, ('000', 2, ['', second]), 0, 3)
        near(p, (1+sign/sqrt(3))/2)
        label = 'swap first two' if second else 'identity'
        print(f'  000, identity then {label}, query 2: target 0, bit rule 0, P(correct) {p:.6%}')
    return histogram


def controls(histogram, baseline):
    """Z-dephase each link independently by shrinking X,Y by t in [0,1].

    In the signed path histogram all three axes are uniform and independent.
    On the middle link only Z and X survive averaging over determinant signs.
    The mean retained factors are therefore (1+2a)/3, (1+b)/3, (1+2c)/3.
    Their product times 1/(2 sqrt(3)) gives the gain of this fixed circuit.
    """
    def score(a, b, c):
        weights = [(None, 1, t, t) for t in (a, b, c)]
        mass = sum(n*s*weights[0][i]*weights[1][j]*weights[2][k]
                   for (i, j, k, s), n in histogram.items())
        p = .5 + mass/(2*sqrt(3)*sum(histogram.values()))
        near(p, .5 + (1+2*a)*(1+b)*(1+2*c)/(54*sqrt(3)))
        return p

    for values in product((0, .25, .5, .75, 1), repeat=3):
        score(*values)
    for label, links in [('ideal', (1, 1, 1)), ('middle only', (1, 0, 1)),
                         ('final only', (1, 1, 0)), ('all links', (0, 0, 0))]:
        print(f'  {label:12s}  {score(*links):.6%}')
    lo, hi = 0., 1.
    for _ in range(50):
        t = (hi + lo)/2
        if score(t, t, t) > baseline:
            hi = t
        else:
            lo = t
    near(score(lo, lo, lo), float(baseline))
    print(f'Equal transverse retention per link must exceed {lo:.9f} '
          f'to beat {baseline} with these gates.')
    print('Middle-only dephasing leaves two coherent outer links. '
          'These controls hold the protocol fixed.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-qasm', action='store_true', help='parse every two-relay export')
    opts = parser.parse_args()
    print('Second software implementation. No hardware execution or external replication.')
    small, large = effects(2), effects(3)
    zero_error(small, 2)
    zero_error(large, 3)
    scores = classical(large)
    square(small)
    controls(circuit_audit(large, opts.all_qasm), scores[2])


if __name__ == '__main__':
    main()
