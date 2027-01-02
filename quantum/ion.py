#!/usr/bin/env python3
"""Secondary analysis of published trapped-ion counts, offline by default.

Source: Blume-Kohout et al., Nat Commun 8, 14485 (2017).
Optional --verify PATH checks the CSV against a checkout of the authors'
supplement at fc939f90f7a2b32a20aec34f36465259f38837a3.
No measurement is inferred at an intermediate step of any single shot.
"""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from itertools import product
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def outcomes(verify=None):
    data = defaultdict(dict)
    files = {}
    with (HERE/'data/ion.csv').open(encoding='utf-8') as f:
        for row in csv.DictReader(f):
            name, seq = row['source'], row['sequence']
            k, n = int(row['plus']), int(row['total'])
            if not 0 <= k <= n or n == 0 or Path(name).name != name:
                raise ValueError(row)
            if verify:
                if name not in files:
                    files[name] = (verify/'ExperimentalData'/name).read_text().splitlines()
                record = files[name][int(row['line'])-1].split()
                if (record[0], float(record[1]), int(record[2])) != (seq,k,n):
                    raise ValueError(row)
            ops = re.sub(r'\((G[xyi])\)\^(\d+)',lambda m:m[1]*int(m[2]),seq)
            if ops == '{}':
                ops = ''
            if not re.fullmatch(r'(G[xyi])*',ops) or ops in data[name]:
                raise ValueError(row)
            data[name][ops] = k,n
    if len(data)!=4 or any(len(d)!=23 for d in data.values()):
        raise ValueError('Wrong number of source files or sequences')
    return data


def promise():
    # Inputs uniform on four base-four digits subject to even sum.
    weights = Counter(sum(v) for v in product(range(4),repeat=4) if sum(v)%2==0)
    if list(sorted(weights.values())) != [1,1,10,10,31,31,44]:
        raise ValueError(weights)
    # With inputs independently uniform before conditioning, the real part of
    # i**sum vanishes for odd sums. A binary relay is affine in its sign input.
    # Offsets miss the first input and vanish. Maximize products of the four
    # first Fourier sums. The extreme local signs +/-1 suffice, including for
    # the slope of a relay (the alternative constant channel has slope zero).
    sums = {complex(v[0]-v[2], v[1]-v[3]) for v in product((-1,1),repeat=4)}
    bias = max(int((a*b*c*d).real) for a,b,c,d in product(sums,repeat=4))
    best = Fraction(1,2) + Fraction(bias,256)
    if best != Fraction(3,4):
        raise ValueError(best)
    return weights,best


def six_labels(data):
    """Classical control for ideal quarter-turn endpoints, without fitting data."""
    # 1, 2, 3 denote +X, +Y, +Z. A minus sign denotes the opposite pole.
    rotations = {'Gx': (1, 3, -2), 'Gy': (-3, 2, 1), 'Gi': (1, 2, 3)}
    def readout(ops):
        label = 3
        for i in range(0, len(ops), 2):
            axes = rotations[ops[i:i+2]]
            label = (1 if label > 0 else -1) * axes[abs(label)-1]
        return {3: 0, -3: 1}.get(label, Fraction(1, 2))
    for sequences in data.values():
        for ops in sequences:
            # Direct complex amplitudes of ideal pi/2 turns from |0>.
            # Factor out 1/sqrt(2) from each non-identity rotation.
            a, b, scale = 1, 0, 1
            for gate in re.findall('G[xyi]', ops):
                if gate == 'Gx':
                    a, b, scale = a-1j*b, b-1j*a, 2*scale
                elif gate == 'Gy':
                    a, b, scale = a-b, b+a, 2*scale
            if (b*b.conjugate()).real != scale*readout(ops):
                raise ValueError('Six-label control failed for '+ops)
    print('Six classical labels match the ideal endpoints for all selected sequences.')
    print('This control uses more than one bit. No fit to noisy counts.')


def test_three_states():
    """Integer check of the bound on a grid (not the continuous proof)."""
    rows = [(a,b,4-a-b) for a in range(5) for b in range(5-a)]
    tested = 0
    for T in product(rows,repeat=3):
        # T/4 is stochastic. Maximize over deterministic preparations and
        # readout vectors. The objective is linear in each of those.
        for i in range(3):
            v = tuple(int(i==j) for j in range(3))
            coeff = [0]*3
            for n,w in enumerate((-1,0,3,0,-3,0,1)):
                for j in range(3):
                    coeff[j] += w*v[j]*4**(6-n)
                v = tuple(sum(v[k]*T[k][j] for k in range(3)) for j in range(3))
            if 45*sum(max(0,x) for x in coeff)>164*4**6:
                raise ArithmeticError(T)
        tested += 1
    print(f'Classical control: {tested} quarter-grid stochastic matrices '
          'passed the three-state bound 164/45.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',type=Path)
    args = parser.parse_args()
    data = outcomes(args.verify)
    print('Published single-ion counts, separate circuit preparations. No new job.')
    print('Exploratory selection from four of five published GST runs, 23 rows per run.')
    print('Same gate inventory. A = Gy Gx Gx, B = Gx Gx Gy.')
    print('date         stop A,B     +Gy A,B     +Gx A,B    shots per row')
    summed = [0]*6
    total = 0
    for name,d in sorted(data.items()):
        values = [d[s+t] for t in ('','Gy','Gx') for s in ('GyGxGx','GxGxGy')]
        n = values[0][1]
        if not all(m==n for k,m in d.values()):
            raise ValueError(name)
        v = [k for k,m in values]
        summed = [a+b for a,b in zip(summed,v)]
        total += n
        print(f'{name[:10]}   {v[0]:3d},{v[1]:3d}     {v[2]:3d},{v[3]:3d}     {v[4]:3d},{v[5]:3d}      {n}')
    print('pooled       '+'     '.join('%3d,%3d'%tuple(summed[j:j+2]) for j in (0,2,4))+f'      {total}')
    print('absolute gaps (percentage points):',
          *(f'{100*abs(summed[j]-summed[j+1])/total:.4f}' for j in (0,2,4)))
    six_labels(data)
    print('Repeated quarter turns. Time-homogeneous two-state mixture gap bound 1/4.')
    for gate in ('Gx','Gy'):
        hist = [sum(d[gate*n][0] for d in data.values()) for n in range(1,5)]
        print(f'{gate}, one to four turns: {hist} / {total}, n=2 vs n=4 gap '
              f'{abs(hist[1]-hist[3])/total:.6%}')
        print('  gaps by date:',*(f'{(d[gate*2][0]-d[gate*4][0])/d[gate][1]:.4%}'
                                    for _,d in sorted(data.items())))
        w = 3*hist[1]-3*hist[3]+sum(d[gate*6][0]-d[''][0] for d in data.values())
        print(f'  three-state contrast W = {w}/{total} = {w/total:.6f}')
    test_three_states()
    if summed != [379,381,761,1,370,367] or total!=770:
        raise ValueError('Archive extraction mismatch')
    weights, maximum = promise()
    print('Separate modulo-four game. Weighted replay only, no party isolation.')
    print('Even totals and multiplicities:',sorted(weights.items()))
    print(f'One-bit benchmark under local inputs: {maximum}')
    print('date          X-axis     Y-axis     shots per source sequence')
    for name,d in sorted(data.items()):
        scores = []
        for axis in ['Gx','Gy']:
            score = Fraction()
            for length,multiplicity in weights.items():
                k,n = d[axis*length]
                score += Fraction(multiplicity,128)*Fraction(k if length%4==2 else n-k,n)
            scores.append(float(score))
        print(f'{name[:10]}   {scores[0]:.5%}   {scores[1]:.5%}   {d[""][1]}')
    print('Rows are reused across tasks and the zero-length row is shared by axes.')
    print('The weights are input frequencies, never extra independent shots.')


if __name__ == '__main__':
    main()
