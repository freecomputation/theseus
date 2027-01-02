#!/usr/bin/env python3
"""Two QEMU guests, request-by-request checks and a machine-readable trace."""
from contextlib import ExitStack
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'relay'))
from vm import VM

MASK = (1 << 32)-1
NAMES = ('full', 'low', 'fold', 'parity', 'stop', 'match')
GUESTS = ('T', 'L')
OTHER = {'T':'L', 'L':'T'}


def require(ok, *details):
    if not ok:
        raise AssertionError(details)


def rol(s, n=5):
    n %= 32
    return ((s << n) | (s >> (32-n))) & MASK


def width(p, g):
    return 32 if p in (0, 5) else min(101-g, (32,32,16,1,0)[p])


def size(p, g):
    return (min(8,1+g) if p in (0, 5) else 1) << width(p,g)


BASE = [[sum(size(p,k) for k in range(1,g)) for g in range(102)] for p in range(6)]


def observe(p, s, c):
    return (None, s&1, (s ^ (s >> 16))&1, s.bit_count()&1, None, int(s == (1 << c)))[p]


def packed(p, g, s, c):
    if p in (0,5):
        local = (((c-g) % 8) << 32) + s
    else:
        local = sum(observe(p,rol(s,5*(i+1)),0) << i for i in range(width(p,g)))
    return BASE[p][g]+local


def fields(letter, values):
    return letter + ''.join(f' {x:08x}' for x in values)


def expected(seq, p):
    """Uninterrupted computation. No use of an installed representative."""
    s = c = total = history = 0
    for i,(x,b) in enumerate(seq):
        g = i+1
        s = rol(s) ^ ((x+i) & MASK)
        c = (c+1+b) % 8
        stop = int(g == 101)
        if not stop:
            for k in range(10*i,10*g):
                total += 1000-k
                history ^= total
        if p == 0:
            row = [g, 4003 if stop else 40*g, 6 if stop else 4, stop,
                   0 if stop else 1001-10*g, 1, total, history, s, c]
        else:
            row = [stop] if p == 4 else [stop,observe(p,s,c)]
        yield fields('R',row), None if stop else packed(p,g,s,c)


def sequences():
    rng = Random(48001)
    yield 'seed48001', [(rng.getrandbits(32),rng.randrange(2)) for _ in range(101)]
    yield 'wrap', [((MASK, 0, 0x80000000, 1)[i%4], (i//3)%2) for i in range(101)]
    # Force hits and misses for the rare nonlinear predicate.
    s = c = 0
    requests = []
    for i in range(101):
        b = int(i%5 in (1,3))
        c = (c+1+b) % 8
        new = (1 << c) ^ (0 if i%2 == 0 else 0x80000000)
        requests.append((((new ^ rol(s))-i) & MASK, b))
        s = new
    yield 'targeted', requests


class Trial:
    def __init__(self, machines, file):
        self.vm = machines
        self.file = file

    def ask(self, side, cmd, want=None):
        answer = self.vm[side].ask(cmd)
        self.file.write(f'{side}\t{cmd}\t{answer}\n')
        if want is not None:
            require(answer == want, side, cmd, answer, want)
        return answer

    def start(self, side, p):
        self.ask(side, f'0{p:x}', 'OK')

    def load(self, side, p, code):
        self.ask(side, f'1{p:x}{code:016x}', 'OK')

    def export(self, side, code):
        answer = self.ask(side, '3', fields('K',[code >> 32,code & MASK]))
        return int(answer[2:].replace(' ',''),16)

    def step(self, side, x, b, want):
        return self.ask(side, f'2{x:08x}{b}', want)

    def chains(self):
        runs = moves = 0
        for p,name in enumerate(NAMES):
            for source,seq in sequences():
                ref = list(expected(seq,p))
                for start in GUESTS:
                    for switching in (False,True):
                        side = start
                        self.start(side,p)
                        for (x,b),(reply,code) in zip(seq,ref,strict=True):
                            self.step(side,x,b,reply)
                            if switching and code is not None:
                                wire = self.export(side,code)
                                self.ask(side,'2000000000','INVALID')
                                side = OTHER[side]
                                self.load(side,p,wire)
                                moves += 1
                        self.ask(side,'3','INVALID')
                        runs += 1
                print(f'chains {name:6s} {source:10s} 2 uninterrupted + 2 alternating, 200 transfers')
        require((runs,moves)==(72,3600),runs,moves)
        print('complete runs',runs,'alternating transfers',moves)

    def boundaries(self):
        rounds = 0
        for p,name in enumerate(NAMES):
            k = BASE[p][101]
            for side in GUESTS:
                for g in range(1,101):
                    for code in sorted({BASE[p][g],BASE[p][g+1]-1}):
                        self.load(side,p,code)
                        self.export(side,code)
                        self.ask(side,'3','INVALID')
                        rounds += 1
                for bad in (k,(1 << (k-1).bit_length())-1,(1 << 64)-1):
                    self.start(side,p)
                    self.ask(side,f'1{p}{bad:016x}','INVALID')
                    self.ask(side,'2000000000','INVALID')
                self.start(side,p)
                self.ask(side,'3','INVALID')
                self.start(side,p)
                self.ask(side,'2000000002','INVALID')
                self.ask(side,'2000000000','INVALID')
            print('range',name,'classes',k,'bits',(k-1).bit_length())
        for side in GUESTS:
            for bad in ('06','1f0000000000000000','f'):
                self.ask(side,bad,'INVALID')
        require(rounds==2200,rounds)
        print('generation endpoint round-trips',rounds)

    def delay(self):
        # Real prefixes set s to zero or one. Neutralize every suffix addend.
        for p,depth in ((1,32),(2,16)):
            for g in (101-depth,102-depth):
                for side in GUESTS:
                    codes, tails = [], []
                    for bit in (0,1):
                        seq = [(((bit if i == g-1 else 0)-i) & MASK,0) for i in range(101)]
                        ref = list(expected(seq,p))
                        self.start(side,p)
                        for i in range(g):
                            self.step(side,*seq[i],ref[i][0])
                        codes.append(self.export(side,ref[g-1][1]))
                        self.load(OTHER[side],p,codes[-1])
                        tails.append([self.step(OTHER[side],*seq[i],ref[i][0])
                                      for i in range(g,101)])
                    delta = [i+1 for i,(a,b) in enumerate(zip(*tails)) if a != b]
                    visible = g == 101-depth
                    require(delta == ([depth] if visible else []), delta)
                    require(codes[1]-codes[0] == ((1 << (depth-1)) if visible else 0), codes)
                    print('delayed',NAMES[p],side,'cut',g,'labels',*codes,'differences',delta)

    def matches(self):
        checks = 0
        for g in (7,100):
            for c in range(8):
                for s in [0,MASK]+[1 << i for i in range(32)]:
                    key = packed(5,g,s,c)
                    for b in (0,1):
                        y = rol(s) ^ (1 << ((c+1+b)%8))
                        for miss in (0,1):
                            x = ((y ^ miss)-g) & MASK
                            for side in GUESTS:
                                self.load(side,5,key)
                                self.step(side,x,b,fields('R',[int(g == 100),1-miss]))
                                checks += 1
        require(checks==4352,checks)
        print('targeted match checks',checks)

    def collisions(self):
        # With one fewer bit the high rank aliases rank zero. Check both
        # responses separately in audit.py, including the time of halt.
        for p,name in enumerate(NAMES):
            high = 1 << ((BASE[p][101]-1).bit_length()-1)
            g = max(i for i in range(1,101) if BASE[p][i] <= high)
            require(g>1,g)
            for side in GUESTS:
                self.load(side,p,high)
                self.load(OTHER[side],p,high & (high-1))
                first = None
                for j in range(1,102-g):
                    a,b = (self.ask(who,'2000000000') for who in (side,OTHER[side]))
                    require(a.startswith('R ') and b.startswith('R '),a,b)
                    if a != b and first is None:
                        first = j
                require(first is not None,p,high)
                print('truncate',name,side,'rank',high,'vs 0, cuts',g,'vs 1, first difference',first)


def main():
    base, path = map(Path,sys.argv[1:])
    with path.open('x',encoding='ascii',newline='\n') as out, ExitStack() as stack:
        machines = {}
        for who in GUESTS:
            machines[who] = VM(base,who)
            stack.callback(machines[who].stop)
        t = Trial(machines,out)
        t.chains()
        t.boundaries()
        t.delay()
        t.matches()
        t.collisions()


if __name__ == '__main__':
    main()
