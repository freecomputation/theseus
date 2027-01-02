"""Build a profile per public stage. A stage number conveys no hidden state."""
from pathlib import Path
import sys
from models import signed
from compile44 import solve
from emit import build,emit
from horizon import solve_horizon,extend

LATE=[(3,2),(3,1),(4,1)]
CASES=[(3,1),(3,2),(3,3),(4,2),(5,2),(6,2)]


def compile_stage(m,cert,layers,j):
    outgoing=layers[j+1] if j+1<len(layers) else []
    return build(m,cert,layers[j],outgoing)


if __name__=='__main__':
    profiles=[]
    for d,r in CASES:
        m=signed(d)
        cert=solve(m)
        layers=solve_horizon(d,r)['layers']
        for j in range(r):
            profiles.append(compile_stage(m,cert,layers,j))
        print('PLAN',d,r,'labels',*[len(b) for b in layers])
    for d,r in LATE:
        m=signed(d)
        cert=solve(m)
        layers=extend(d,r)['layers']
        for j in range(r+1):
            profiles.append(compile_stage(m,cert,layers,j))
        print('EXTEND',d,r,'labels',*[len(b) for b in layers])
    emit(profiles,Path(sys.argv[1]))
