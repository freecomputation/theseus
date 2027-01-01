"""Independent small-family enumeration and product tests of compiled tables."""
from itertools import product,combinations
from pathlib import Path
import json
from check import verify,reachable
from compile44 import solve,refute
from chain import solve_chain
from emit import build,BAD
from models import samples,shift,path,signed

if not __debug__:
    raise SystemExit('Enable assertions')


def exhaustive(m,partition=False):
    # Test all subsets directly against raw outputs, not propagated pair edges.
    states=set(reachable(m['steps'],m['start']))
    requirements={}
    for n in range(1,len(states)+1):
        for group in combinations(states,n):
            block=frozenset(group)
            needs=set()
            for rec in m['receivers']:
                side=rec['side']
                cells={frozenset(x for x in block if side[x]==side[s]) for s in block}
                explored=set()
                while cells:
                    cell=cells.pop()
                    explored.add(cell)
                    for a in range(len(m['commands'])):
                        outcomes=[m['steps'][x][a] for x in cell]
                        outs={tuple(y[j] for j in rec['mask']) for _,y in outcomes}
                        if len(outs)!=1:
                            break
                        image=frozenset(t for t,_ in outcomes)
                        if image not in explored:
                            cells.add(image)
                    else:
                        continue
                    break
                else:
                    needs.update(explored)
                    continue
                break
            else:
                requirements[block]=needs
    for k in range(1,len(states)+1):
        for cover in combinations(requirements,k):
            if partition and sum(map(len,cover))!=len(states):
                continue
            if states!=set().union(*cover):
                continue
            if all(any(image<=b for b in cover) for block in cover for image in requirements[block]):
                return k
    raise AssertionError('missing singleton cover')


def product_check(m,t,repeat):
    # Independently traverse all pairs of reference and compiled states.
    # A repeated handoff may occur at every reachable pair, including back-to-back.
    install={(r,z,k):i for r,z,k,i in t['install']}
    seen=set()
    todo={(m['start'],t['start'],-1)}
    transitions=0
    while todo:
        s,i,r=todo.pop()
        if (s,i,r) in seen:
            continue
        seen.add((s,i,r))
        row=t['rows'][i]
        if repeat or r==-1:
            k=row[0]
            assert s in t['blocks'][k]
            for j,rec in enumerate(m['receivers']):
                nxt=install[j,rec['side'][s],k]
                todo.add((s,nxt,j))
                transitions+=1
        else:
            assert row[0]==BAD
        for a,(target,values) in enumerate(m['steps'][s]):
            nxt,reply=row[1+2*a:3+2*a]
            want=None if r==-1 else [values[j] for j in m['receivers'][r]['mask']]
            assert t['replies'][reply]==want
            todo.add((target,nxt,r))
            transitions+=1
    return len(seen),transitions


def examples():
    for name,m in samples().items():
        assert json.loads(Path(__file__).with_name(name+'.json').read_text())==m
        cert=solve(m)
        verify(m,cert)
        chain=solve_chain(m,cert)
        stats=[]
        for b in (None,chain['blocks']):
            t=build(m,cert,b)
            stats.extend(product_check(m,t,b is not None))
        if name!='shift':
            assert chain['count']==exhaustive(m)
        if name=='signed':
            assert (cert['count'],chain['pair_colors'],chain['count'])==(2,2,6)
        if name.startswith('path'):
            n=len(m['steps'])
            assert chain['count']==n-1 and exhaustive(m,True)==n
        print('PRODUCT',name,*stats)
    m=samples()['ring']
    for codes in product(range(2),repeat=5):
        proof=refute(m,list(codes))
        assert proof and proof['left_outputs']!=proof['right_outputs']
    print('PASS 32 one-bit pointer maps refuted')


def small():
    # All 3-state two-command transition graphs x eight side-conflict choices.
    # A blind observer is present throughout, disconnected states are ignored.
    checked=0
    for target in product(range(3),repeat=6):
        m=dict(start=0,commands=['a','b'],channels=['id','zero'],
               steps=[[[target[2*i+a],[i,0]] for a in range(2)] for i in range(3)])
        for mask in range(8):
            recs=[dict(name='blind',mask=[1],side=[0,0,0])]
            for j in range(3):
                if (mask>>j)&1:
                    recs.append(dict(name=str(j),mask=[0],side=[int(s==j) for s in range(3)]))
            m['receivers']=recs
            c=solve_chain(m,solve(m))
            assert c['count']==exhaustive(m)
            checked+=1
    assert checked==5832
    print('PASS',checked,'three-state contracts compared to direct enumeration')


def families():
    for d in range(2,6):
        m=signed(d)
        c=solve_chain(m,solve(m))
        assert c['count']==2*d and c['pair_colors']==2
    for n in range(3,10):
        m=path(n)
        c=solve_chain(m,solve(m))
        assert c['count']==n-1 and c['pair_colors']==(n+1)//2
    for width in range(1,5):
        m=shift(width)
        cert=solve(m)
        assert cert['bits']==2 and solve_chain(m,cert)['bits']==width+1
    # Every pair in the lower-bound clique, and every omitted suffix.
    checks=0
    for width in range(1,9):
        for budget in range(width+2):
            d=min(width,budget+1)
            low=width-d
            for x,y in combinations(range(1<<d),2):
                diff=(x^y)<<low
                pushes=width-(diff&-diff).bit_length()
                assert 0<=pushes<=budget
                assert ((diff<<pushes)%(1<<width))==1<<(width-1)
                checks+=1
            for x in range(1<<width):
                masked=(x>>low)<<low
                for pushes in range(budget+1):
                    assert (((x^masked)<<pushes)>>(width-1))&1==0
    print('PASS signed d=2..5, path n=3..9, shift m=1..4, clique comparisons',checks)


if __name__=='__main__':
    examples()
    small()
    families()
