"""Offline verification of the finite horizon live transcripts.

Replay the live test schedule directly on the logical machine and the
declared layered covers. Compare the reference transcript, including
its symbol numbers, to the observed hashes. Check arbitrary continuation
by exhausting reference/generated row pairs, including all legal cuts.
"""
from hashlib import sha256
from pathlib import Path
import sys
from compile44 import solve
from emit46 import compile_stage,CASES,LATE
from models import signed
from horizon import solve_horizon,extend
from live46 import cases,extra_cases
from test46 import verify


def audit_product(m,tables):
    start=tables[0]['start']
    queue=[(0,start,0,-1)]
    reached=set()
    transitions=0
    maps=[{(r,z,k):row for r,z,k,row in t['install']} for t in tables]
    while queue:
        j,row,x,receiver=queue.pop()
        if (j,row,x,receiver) in reached:
            continue
        reached.add((j,row,x,receiver))
        profile=tables[j]
        cells=profile['rows'][row]
        for cmd,(y,reply) in enumerate(m['steps'][x]):
            nxt,symbol=cells[2*cmd+1:2*cmd+3]
            expected=None if receiver<0 else [reply[receiver]]
            assert profile['replies'][symbol]==expected
            queue.append((j,nxt,y,receiver))
            transitions+=1
        dest=j+int(receiver>=0)
        if dest<len(tables):
            for r,rec in enumerate(m['receivers']):
                nxt=maps[dest][r,rec['side'][x],cells[0]]
                queue.append((dest,nxt,x,r))
                transitions+=1
        else:
            assert cells[0]==65535
    return len(reached),transitions


def replay(d,r,late=False):
    m=signed(d)
    result=extend(d,r) if late else solve_horizon(d,r)
    turns=len(result["layers"])
    verify(d,turns,result)
    layers=result['layers']
    cert=solve(m)
    tables=[compile_stage(m,cert,layers,j) for j in range(turns)]
    print('PRODUCT',d,r,*audit_product(m,tables))
    runs=commands=0
    digest=sha256()
    for start in range(2):
        schedule=extra_cases(d,r,layers) if late else cases(d,r,layers)
        for s,who,words in schedule:
            runs+=1
            cell={s}
            for j,receiver in enumerate(who):
                k=next(key for key,group in enumerate(layers[j]) if cell<=set(group))
                z=m['receivers'][receiver]['side'][s]
                cell={x for x in layers[j][k] if m['receivers'][receiver]['side'][x]==z}
                assert s in cell
                digest.update(bytes([start,j,s,k,receiver,z,len(words[j])]))
                for a in words[j]:
                    s,out=m['steps'][s][a]
                    cell={m['steps'][x][a][0] for x in cell}
                    symbol=tables[j]['replies'].index([out[receiver]])
                    digest.update(bytes([a,symbol]))
                    commands+=1
    prefix="LATE" if late else "E46"
    return f"{prefix} {d} {r} {result['count']} {runs} {turns*runs} {commands} {digest.hexdigest()}"


def audit(path):
    rows=path.read_text().splitlines()
    expected=[replay(d,r) for d,r in CASES]
    expected.extend(replay(d,r,True) for d,r in LATE)
    observed=[row for row in rows if row.startswith(("E46 ","LATE "))]
    assert observed==expected,(observed,expected)
    assert [row for row in rows if row.startswith('LIMIT ')]==[
        f'LIMIT {order} required 8 available 4 missing 001 010 100 111' for order in ('TL','LT')]
    assert rows.count('PASS live finite horizons')==1
    totals=[sum(int(row.split()[k]) for row in expected) for k in (4,5,6)]
    print('PASS runs, installations, checked commands',*totals)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    audit(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('results46.txt'))
