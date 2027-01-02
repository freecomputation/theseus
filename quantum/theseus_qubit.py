#!/usr/bin/env python3
"""A one-qubit variant of the Theseus blind relay. Python 3.9+, standard library.

    python3 theseus_qubit.py
    python3 theseus_qubit.py --qasm 01 FSRF 1 > trial.qasm
    python3 theseus_qubit.py --chain-qasm 010 2 SRF RF > chain.qasm

The export commands print illustrative two- and three-index OpenQASM 2 circuits.
For three indices supply the bits, the query index (0,1,2), then one RSF word
per relay. A word should come from the 48 equally likely effects, not arbitrary
random characters. Use closure(operations(3),3).values() as a representative list.
Bits are ordered x0,x1[,x2]. R rotates, S exchanges indices 0 and 1, F toggles
answer 0. Index 0 uses Z, 1 uses X, 2 uses Y. A single file reveals the protocol to
its executor, so this is a calibration circuit, not a separated-device test.
No remote calls, shot generation, or hardware access. The only measured
inputs below are published results from other laboratories.

Model: https://github.com/freecomputation/theseus/blob/ce33a0f7951470c5e1923115ac679b6cb6346c30/continuity/horizon.md
QRACs: https://arxiv.org/abs/0810.2937 and https://arxiv.org/abs/1701.08713
Universal NOT: https://arxiv.org/abs/quant-ph/9901053
"""
import argparse
import itertools as it
from math import cos, sin, pi, sqrt, isclose, hypot
from collections import deque


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def close(a, b):
    check(isclose(a, b, abs_tol=1e-11, rel_tol=1e-11), (a, b))


def classical(d, k=2):
    """Search every encoder and deterministic best response for each decoder cell."""
    words = list(it.product((0, 1), repeat=d))
    best = tested = 0
    for enc in it.product(range(k), repeat=len(words)):
        groups = [[x for x, m in zip(words, enc) if m == j] for j in range(k)]
        wins = 0
        for group in groups:
            for i in range(d):
                ones = sum(x[i] for x in group)
                wins += max(ones, len(group)-ones)
        best = max(wins, best)
        tested += 1
    return best / (d*len(words)), tested, tested * 2**(k*d)


# A tuple (2,-1,3) means (r1,-r0,r2). Ordered axes Z,X,Y are right-handed.
def apply(m, vec):
    return tuple((1 if j > 0 else -1) * vec[abs(j)-1] for j in m)


def det(m):
    inversions = sum(abs(x) > abs(y) for x, y in it.combinations(m, 2))
    return (-1)**(inversions + sum(x < 0 for x in m))


def operations(d):
    a = tuple(range(1, d+1))
    return dict(R=a[-1:]+a[:-1], S=(2, 1)+a[2:], F=(-1,)+a[1:])


def closure(generators, d):
    start = tuple(range(1, d+1))
    paths = {start: ''}
    queue = deque([start])
    while queue:
        m = queue.popleft()
        for label, g in generators.items():
            n = apply(g, m)
            if n not in paths:
                paths[n] = paths[m] + label
                queue.append(n)
    return paths


def rotation(m):
    # Extend the square's unused Y axis. For the cube, represent det(M)*M.
    if len(m) == 2:
        return m + (3*det(m),)
    return tuple(det(m)*j for j in m)


def gate(state, name):
    a, b = state
    if name == 'H':
        return ((a+b)/sqrt(2), (a-b)/sqrt(2))
    if name == 'S':
        return a, 1j*b
    if name == 'X':
        return b, a
    if name == 'Y':
        return -1j*b, 1j*a
    if name == 'Z':
        return a, -b
    raise ValueError(name)


def run(state, gates):
    for g in gates:
        state = gate(state, g)
    return state


def vector(state):
    a, b = state
    close(abs(a)**2 + abs(b)**2, 1)
    return (abs(a)**2 - abs(b)**2, 2*(a.conjugate()*b).real,
            2*(a.conjugate()*b).imag)


def encode(signs):
    vals = tuple(s/sqrt(len(signs)) for s in signs)
    z, x, y = vals if len(vals)==3 else vals+(0,)
    a = sqrt((1+z)/2)
    return (a, (x+1j*y)/(2*a))


def audit_group(d):
    """All reachable command effects, codewords, queries and generator extensions."""
    clifford = closure(dict(H=(2, 1, -3), S=(1, -3, 2)), 3)
    check(len(clifford)==24 and all(det(g)==1 for g in clifford), 'rotation group')
    commands = operations(d)
    paths = closure(commands, d)
    check(len(paths)=={2: 8, 3: 48}[d], 'signed permutation group')
    exact = flags = approx = 0
    ideal = (1+1/sqrt(d))/2
    for m in paths:
        sign = det(m) if d==3 else 1
        rot = rotation(m)
        exact += (sign==1)
        # Check composition even when many updates are made in sequence.
        for g in commands.values():
            close(det(apply(g,m)), det(g)*det(m))
            check(rotation(apply(g,m)) == apply(rotation(g),rot), 'composition')
        for word in it.product((1, -1), repeat=d):
            state = encode(word)
            target = apply(m, word)
            result = vector(run(state, clifford[rot]))
            for i, desired in enumerate(target):
                close((1 + desired*sign*result[i])/2, ideal)
                flags += 1
            if sign < 0:
                # Equal mixture of Pauli conjugations followed by R=-M.
                vs = [vector(run(gate(state,p), clifford[rot])) for p in 'XYZ']
                for i, desired in enumerate(target):
                    close((1 + desired*sum(v[i] for v in vs)/3)/2, .5+1/(6*sqrt(3)))
                    approx += 1
    print(f'd={d}: {exact}/{len(paths)} exact code updates without a flag. '
          f'Ideal retrieval {ideal:.6%}.')
    print(f'  Verified {flags} update/input/query combinations '
          f'({"parity flag" if d==3 else "no flag"}), {approx} approximate reflections.')
    if d == 3:
        print(f'  One improper update, unknown cube vertex, fixed readout, no flag: '
              f'{.5+1/(6*sqrt(3)):.6%} attainable and optimal (proof in note).')


def square_plan(bits, word, index):
    # Ry(angle) |0> has Z=cos(angle), X=sin(angle).
    angle = {'00': 1, '01': -1, '10': 3, '11': -3}[bits]
    gates = ''.join({'F':'X', 'R':'H', 'S':'H'}[c] for c in word)
    return angle, gates, 'H' if index else ''


def qasm(bits, word, index):
    n, updates, read = square_plan(bits, word, index)
    print('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\ncreg c[1];')
    print(f'ry({n}*pi/4) q[0];\nbarrier q;')
    for g in updates:
        print(g.lower()+' q[0];')
    print('barrier q;')
    if read:
        print('h q[0];')
    print('measure q[0] -> c[0];')


def audit_square():
    trials = 0
    for length in range(7):
        for word in it.product('RSF', repeat=length):
            for bits, index in it.product(('00','01','10','11'), range(2)):
                n, updates, read = square_plan(bits, word, index)
                expected = list(map(int, bits))
                for g in word:
                    if g == 'F':
                        expected[0] ^= 1
                    else:
                        expected.reverse()
                state = (cos(n*pi/8), sin(n*pi/8))
                prob = abs(run(state, updates+read)[expected[index]])**2
                close(prob, (1+1/sqrt(2))/2)
                trials += 1
    print(f'  Two-index gate plan: {trials} cases through length 6 passed.')


# Transcribed numerical counts, without wave-plate angles, from Table I.
# Giulio Foletto, Luca Calderaro, Giuseppe Vallone and Paolo Villoresi,
# Experimental demonstration of sequential quantum random access codes,
# Phys. Rev. Research 2, 033205 (2020), doi:10.1103/PhysRevResearch.2.033205
# https://creativecommons.org/licenses/by/4.0/  (CC BY 4.0).
# Each row begins x0 x1 y b z c, concatenated, then the 11 counts for
# strength settings 0.0, 0.1, ... 1.0. Values are coincidences in 2 s.
COUNTS = """
000000  2864 4709 5062 5313 5797 5379 5779 6437 6278 6517 6618
000001  450 624 502 461 356 274 219 138 98 36 1
000010  2840 4298 4461 4472 4363 4277 4209 4249 4137 3874 3396
000011  529 986 1200 1400 1561 1638 1978 2145 2483 2627 3521
000100  2988 3736 3402 2885 2298 1810 1486 1036 685 332 8
000101  425 784 792 863 861 801 927 954 1039 1021 1096
000110  2944 4000 3798 3643 3373 2925 2422 2111 1709 1258 511
000111  598 657 432 353 177 118 44 16 18 101 563
001000  2852 4476 4325 4556 4647 3964 4233 4026 4317 3797 3423
001001  432 846 948 1172 1354 1491 1714 1872 2319 2459 3331
001010  2799 4492 4704 5124 5454 5270 5664 5809 6278 6565 6454
001011  570 716 688 533 434 354 314 209 149 82 1
001100  2970 4161 3992 3534 3447 2407 2543 2135 1931 1458 632
001101  475 563 370 241 132 47 21 6 40 124 627
001110  2967 3849 3494 2881 2520 1984 1657 1132 816 358 3
001111  565 857 907 991 1035 1024 1058 1087 1218 1169 1227
010000  2757 4524 5024 5048 5342 5312 5971 6066 6399 6337 6672
010001  554 693 627 548 442 400 293 206 134 71 1
010010  540 886 1127 1258 1451 1338 1990 2062 2415 2703 3462
010011  3006 4363 4543 4409 4451 3995 4320 4021 4062 3832 3522
010100  2999 3960 3516 2957 2426 1949 1654 1113 746 403 9
010101  561 885 972 962 1047 939 1162 1068 1205 1242 1248
010110  456 547 402 281 169 82 23 7 20 129 701
010111  2981 4118 4014 3712 3373 2819 2725 2168 1952 1419 575
011000  2889 3920 3767 3441 3080 2788 2441 2015 1761 1300 513
011001  558 677 483 339 198 92 42 10 11 91 617
011010  415 692 803 861 899 896 984 980 992 967 1151
011011  2996 3923 3428 2983 2594 1868 1485 1122 723 339 10
011100  2782 4381 4514 4463 4530 4358 4474 4188 4445 3852 3493
011101  575 946 1152 1370 1568 1664 1984 2234 2556 2754 3472
011110  584 712 625 514 526 390 326 223 168 103 4
011111  2875 4625 5018 5150 5543 5709 6184 6094 6379 6315 6570
100000  540 854 930 953 1043 1008 1058 1140 1170 1159 1174
100001  2920 3788 3365 2771 2268 1794 1416 1124 685 343 10
100010  2827 4005 3724 3382 3210 2822 2602 2215 1810 1474 598
100011  443 528 346 242 151 54 16 7 53 147 652
100100  443 580 467 374 352 266 188 150 73 23 6
100101  2757 4601 4685 5179 5466 5458 5724 5854 6204 6432 6628
100110  2766 4380 4347 4296 4365 4190 4357 4141 3959 3767 3128
100111  376 829 1007 1175 1370 1542 1723 1889 2290 2532 3253
101000  576 994 1153 1290 1504 1729 1860 2180 2546 2725 3414
101001  2872 4271 4389 4500 4339 4071 4244 4275 4031 4108 3212
101010  2979 4670 4999 5214 5531 5557 6258 6090 6263 6660 6219
101011  423 571 498 480 392 270 236 152 97 46 5
101100  520 551 412 283 150 94 25 1 33 114 586
101101  2914 4136 3730 3380 2996 2664 2379 1995 1757 1296 523
101110  2997 3692 3306 2869 2304 1843 1542 1030 669 293 13
101111  383 686 706 816 816 887 945 961 1040 1043 970
110000  415 691 744 762 838 860 950 1013 977 1059 1043
110001  2975 3948 3352 2930 2434 1904 1535 1066 755 353 8
110010  506 562 406 246 165 92 28 2 30 119 555
110011  2859 3977 3695 3384 2984 2687 2509 2011 1765 1392 515
110100  551 776 649 599 430 402 281 268 171 82 6
110101  2916 4722 5020 5356 5233 5407 5946 6202 6538 6627 6289
110110  523 935 992 1230 1421 1563 1901 1947 2379 2728 3400
110111  2904 4386 4334 4475 4119 4218 4205 3970 3940 3914 2964
111000  462 479 386 228 146 64 15 7 36 119 637
111001  2942 4123 3801 3568 3064 2703 2678 2145 1817 1458 590
111010  542 837 879 986 937 1034 1055 1002 1139 1114 1225
111011  2844 3816 3398 2632 2203 1872 1467 1012 731 317 8
111100  497 910 1149 1300 1466 1675 1874 2055 2370 2581 3239
111101  2969 4372 4605 4466 3927 4339 4399 4043 3961 3899 3235
111110  460 588 466 428 283 238 217 131 77 30 8
111111  2710 4428 4619 5019 4935 5534 5571 5918 6186 6298 6435
"""


def data():
    out = {}
    for k, row in enumerate(COUNTS.strip().splitlines()):
        key, *v = row.split()
        check(key == f'{k:06b}' and len(v)==11, 'Table I key or column count')
        out[tuple(map(int,key))] = tuple(map(int,v))
    check(len(out)==64 and sum(map(sum,out.values()))==1514941, 'Table I total')
    return out


def scores(counts, strength):
    # Equally weight settings. Approximate SEs include counting noise only,
    # assuming independent Poisson scans. They do not capture systematic error.
    groups = [[], [], []]
    total = 0
    for a, h, y, z in it.product((0,1), repeat=4):
        x = (a,h)
        win = [0,0,0]
        n = 0
        for b, c in it.product((0,1), repeat=2):
            k = counts[a,h,y,b,z,c][strength]
            n += k
            first, second = b==x[y], c==x[z]
            for j, ok in enumerate((first,second,first and second)):
                win[j] += k*ok
        total += n
        for j in range(3 if y!=z else 2):
            groups[j].append((win[j]/n,n))
    check(list(map(len,groups)) == [16,16,8], 'conditioning')
    def mean_se(g):
        return (sum(p for p,n in g)/len(g), sqrt(sum(p*(1-p)/n for p,n in g))/len(g))
    return total, [mean_se(g) for g in groups]


def flux():
    # Knee et al., Nat. Commun. 7, 13253 (2016), Fig. 2c, Eq. 7.
    # https://doi.org/10.1038/ncomms13253 . Rounded means and errors of differences.
    # (no intervention, intervention, uncertainty in the difference)
    table = [(0.053870,0.027258,0.000438), (0.055234,0.071118,0.000609),
             (0.123592,0.033804,0.000612)]
    d = [(b-a)/2 for a,b,_ in table]  # convert from +/-1 to P(+1)
    low, high = sorted(d[:2])
    gap = low-d[2]
    close(gap,.031588)
    std = hypot(table[0][2],table[2][2])/2
    print(f'Flux-qubit change in P(+1): mixture [{low:.4%}, {high:+.4%}], '
          f'test {d[2]:.4%}, outside by {gap*100:.4f} pp ({gap/std:.2f} SE).')



def sign(x):
    return 1 if x > 0 else -1


def brute_classical(d, flips_only):
    """All encoder/decoder pairs. Optimize the relay separately at each local input.
    A relay has 2 choices at each of 2*len(masks) entries. Since their
    contributions add, maximizing entry by entry covers every relay table.
    Both decoder strings and the sign vectors are indexed by coordinate.
    """
    words = list(it.product((-1,1), repeat=d))
    masks = list(closure(operations(d),d))
    if flips_only:
        masks = [m for m in masks if all(abs(j)==i+1 for i,j in enumerate(m))]
    # The correlation contributed by the constant part of any decoder cancels.
    # For each pair of decoder strings b0,b1, only b=(b1-b0)/2 matters.
    # Enumerate distinct half-differences, then every possible encoder moment.
    dec = {tuple((l-r)//2 for l,r in zip(p,q)) for p,q in it.product(words, repeat=2)}
    vectors = set()
    for enc in it.product((-1,1), repeat=len(words)):
        vectors.add(tuple(sum(s*x[j] for s,x in zip(enc,words)) for j in range(d)))
    maximum = 0
    for v in vectors:
        images = [apply(m,v) for m in masks]
        for b in dec:
            # optimizing either repeat or invert; a constant relay scores zero bias
            bias = sum(abs(sum(l*r for l,r in zip(b,w))) for w in images)
            maximum = max(maximum,bias)
    score = .5 + maximum/(2*len(masks)*d*len(words))
    close(score,.5+1/(2*d))
    print(f'  d={d}, {len(masks)} updates: one classical blind relay {score:.6%} '
          f'({len(vectors)} moments, {len(dec)} decoder differences).')



def rotation_for_step(m, square):
    """Keep two columns when leaving a square, two rows on the return."""
    pos = next(j for j,t in enumerate(m) if abs(t)==3) if square else 2
    return tuple(t*det(m) if j==pos else t for j,t in enumerate(m))


CLIFFORD_WORDS = closure(dict(H=(2, 1, -3), S=(1, -3, 2)), 3)


def chain_plan(bits, index, commands):
    """Gate names are upper case. S as a gate is the phase gate, not a swap.
    Each string in commands describes one relay's signed permutation.
    An empty string is identity, and still counts as one relay.
    """
    from math import acos, atan2
    square = bool(len(commands)%2)
    a,b,c = [1-2*int(t) for t in bits]
    theta = acos(a / sqrt(2 if square else 3))
    phi = atan2(0 if square else c, b)
    library = CLIFFORD_WORDS
    stages = []
    for word in commands:
        m = (1,2,3)
        for g in word:
            m = apply(operations(3)[g],m)
        stages.append(library[rotation_for_step(m,square)])
        square = not square
    return theta, phi, stages, ('','H','SSSH')[index]


def chain_qasm(bits,index,commands):
    theta,phi,stages,read = chain_plan(bits,index,commands)
    print('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\ncreg c[1];')
    print(f'ry({theta:.16f}) q[0];\nrz({phi:.16f}) q[0];')
    for block in stages+[read]:
        print('barrier q;')
        for g in block:
            print(g.lower()+' q[0];')
    print('measure q[0] -> c[0];')


def check_gate_plans():
    # Check all local rotations on the 6 axis eigenstates, and every
    # preparation and readout for both parities. Absolute phase is immaterial.
    import cmath
    lib = closure(dict(H=(2, 1, -3), S=(1, -3, 2)), 3)
    for m in closure(operations(3),3):
        for square in (True,False):
            rot = rotation_for_step(m,square)
            for i,z in it.product(range(3), (-1,1)):
                r=tuple(z*int(i==j) for j in range(3))
                state=(0,1) if r[0]==-1 else (1,0) if r[0]==1 else (1/sqrt(2),(r[1]+1j*r[2])/sqrt(2))
                actual=vector(run(state,lib[rot]))
                for a,b in zip(actual,apply(rot,r)):
                    close(a,b)
    for bits in it.product('01', repeat=3):
        for index,commands in it.product(range(3), ([],[''],['RSF'],['SRF','RF'])):
            theta,phi,stages,read=chain_plan(bits,index,commands)
            state=cos(theta/2),cmath.exp(1j*phi)*sin(theta/2)
            vals=tuple(1-2*int(t) for t in bits)
            if len(commands)%2:
                vals=vals[:2]+(0,)
            # The corrected coordinate need not agree with the true word on
            # each trial. Compute the target Bloch coordinates independently.
            square=bool(len(commands)%2)
            for word in commands:
                odd = (word.count('S') + word.count('F'))%2
                if square and odd:
                    vals=(*vals[:2], -vals[2])
                for ch in word:
                    if ch=='F':
                        vals=(-vals[0], *vals[1:])
                    elif ch=='S':
                        vals=(vals[1], vals[0], vals[2])
                    else:
                        vals=(vals[2], vals[0], vals[1])
                if not square and odd:
                    vals=(*vals[:2], -vals[2])
                square=not square
            p0=abs(run(state,''.join(stages)+read)[0])**2
            close(p0,(1+vals[index]/sqrt(3-len(commands)%2))/2)
    print('  Three-index circuit: all 96 stage rotations and 96 readout examples passed.')


def multirelay(n):
    """Full distribution for the achieving protocols, not a moment recursion.
    Track updated sign word, qubit Bloch vector in units 1/sqrt(k), and
    classical message. Integer masses pool equal states after each stage.
    Independent signed permutations on each pass. No random sampling.
    """
    from collections import Counter
    masks = list(closure(operations(3),3))
    square = bool(n%2)
    k = 2 if square else 3
    law = Counter()
    for x in it.product((-1,1), repeat=3):
        r = x[:2]+(0,) if square else x
        c = x[0] if square else sign(sum(x))
        law[x,r,c] += 1
    for stage in range(n):
        updated = Counter()
        for m in masks:
            # Keep two columns on the outward step, two rows on the return.
            rot = rotation_for_step(m,square)
            check(det(rot)==1, 'illegal Bloch rotation')
            t = next(t for t in m if abs(t)==1) if square else m[0]
            for (x,r,c),weight in law.items():
                updated[apply(m,x),apply(rot,r),sign(t)*c] += weight
        law = updated
        square = not square
    count = sum(law.values())
    check(count==8*48**n and not square, 'probability mass or stage parity')
    classical = sum(sum(x)*c*w for (x,r,c),w in law.items())
    qubit = sum(sum(a*b for a,b in zip(x,r))*w for (x,r,c),w in law.items())
    pc = .5+classical/(6*count)
    pq = .5+qubit/(6*count*sqrt(k))
    close(pc, .5+1/((6 if n%2 else 4)*3**(n//2)))
    close(pq, .5+(2/3)**(n/2)/(2*sqrt(3)))
    return pc,pq


def audit_two_relays():
    """Compare the actual gate plans to the true answer, averaged over the game.
    No use of the update-rotation rule to determine the correct answer.
    """
    import cmath
    words = list(closure(operations(3),3).values())
    score = cases = 0
    for bits, i, a, b in it.product(('000','001','010','011','100','101','110','111'),
                                     range(3),words,words):
        theta,phi,stages,read = chain_plan(bits,i,[a,b])
        state = cos(theta/2),cmath.exp(1j*phi)*sin(theta/2)
        true = list(map(int,bits))
        for g in a+b:
            if g=='F':
                true[0] ^= 1
            elif g=='S':
                true[0],true[1] = true[1],true[0]
            else:
                true = true[-1:]+true[:-1]
        score += abs(run(state,''.join(stages)+read)[true[i]])**2
        cases += 1
    check(cases==55296, 'two-relay cases')
    close(score/cases, multirelay(2)[1])
    print(f'  Two-relay gate plans: {cases} cases averaged {score/cases:.6%}.')


def audit_chain():
    print('\nXOR masks and full signed permutations. Exact classical best responses.')
    for d in (2,3):
        for flips_only in (True,False):
            brute_classical(d,flips_only)
    print('Three indices, independent uniform signed permutations. '
          'One terminal read, no flag.')
    print('Relays   bit success   qubit success')
    for n in range(9):
        pc,pq=multirelay(n)
        print(f'{n:3d}      {pc:10.6%}      {pq:10.6%}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--chain-qasm', nargs='+', metavar='ARG')
    mode.add_argument('--qasm', nargs=3, metavar=('BITS','COMMANDS','INDEX'))
    args = parser.parse_args()
    if args.chain_qasm:
        a = args.chain_qasm
        if (len(a) < 2 or len(a[0])!=3 or set(a[0])-set('01')
            or a[1] not in ('0','1','2') or set(''.join(a[2:]))-set('RSF')):
            parser.error('Use three bits, index 0, 1 or 2, then one RSF word per relay.')
        chain_qasm(a[0],int(a[1]),a[2:])
        return
    if args.qasm:
        b,w,i = args.qasm
        if b not in ('00','01','10','11') or set(w)-set('RSF') or i not in ('0','1'):
            parser.error('Use two bits, an RSF command word, and index 0 or 1.')
        qasm(b,w,int(i))
        return
    print('Software checks of a bounded-error task, no device measurements.')
    for d,k in ((2,2),(3,2),(2,3)):
        p,n,t = classical(d,k)
        close(p,.75 if k==2 else .875)
        print(f'd={d}, {k} classical symbols: {p:.2%} ({n} encoders, '
              f'{t} deterministic pairs covered by best response).')
    audit_group(2)
    audit_square()
    audit_group(3)
    audit_chain()
    check_gate_plans()
    audit_two_relays()
    print('\nPublished photon counts. Success +/- 1 approximate counting SE.')
    print('eta    counts             first            second    both (different requests)')
    counts = data()
    for a in range(11):
        total, row = scores(counts,a)
        if a==8:
            check(total==133035, 'eta=0.8 total')
            for (p,_),ref in zip(row,(.7794799300773683,.7798811351173024,.49050255996836367)):
                close(p,ref)
        print(f'{a/10:3.1f} {total:9d}  '+'  '.join(f'{p:.5f} +/- {s:.5f}' for p,s in row))
    print('Scanned settings and coincident detections. No loophole-free inference.')
    flux()


if __name__ == '__main__':
    main()
