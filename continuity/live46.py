"""Public-stage protocols in the Theseus and Linux test guests."""
from collections import deque
from contextlib import ExitStack
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from compile44 import prefixes
from emit46 import CASES,LATE
from horizon import solve_horizon,extend
from live import VM,request,source
from models import signed

if not __debug__:
    raise SystemExit('Enable assertions')


def step(d,s,a):
    i,b=divmod(s,2)
    if a==0:
        i=(i+1)%d
    elif a==1:
        i=1-i if i<2 else i
    else:
        assert a==2
        b^=int(i==0)
    return 2*i+b


def images(d,block):
    # For each different set reached from the block, return a shortest word.
    todo=deque([(tuple(sorted(block)),())])
    seen=set()
    while todo:
        cell,word=todo.popleft()
        if cell in seen:
            continue
        seen.add(cell)
        yield cell,word
        for a in range(3):
            todo.append((tuple(sorted(step(d,s,a) for s in cell)),word+(a,)))


def cases(d,r,layers):
    tail=(0,1,2,0)
    if r==1:
        for s,rec in product(range(2*d),range(2)):
            yield s,[rec],[tail]
    elif r==2:
        for block in layers[0]:
            for cell,word in images(d,block):
                for s,last in product(block,range(2)):
                    yield s,[1,last],[word,tail]
        for s,a,last in product(range(2*d),range(3),range(2)):
            yield s,[0,last],[(a,),tail]
    else:
        gaps=[(),(0,),(1,),(2,)]
        for s,recs,w,v in product(range(2*d),product(range(2),repeat=3),gaps,gaps):
            yield s,recs,[w,v,tail]


def extra_cases(d,previous,layers):
    # Each prefix yields the same old final label 0 in the blind service.
    # Collectively these histories realize all d possible indices there.
    first=layers[0][0]
    full=layers[previous-1][0]
    if previous==1:
        starts=[(s,[]) for s in first]
    else:
        starts=[(s,[word]) for cell,word in images(d,first) if set(cell)<=set(full)
                for s in first]
    for target,word in images(d,full):
        reached=set()
        for s,pre in starts:
            x=s
            for part in pre+[word]:
                for cmd in part:
                    x=step(d,x,cmd)
            reached.add(x)
            yield s,[1]*previous+[0],pre+[word,(0,1,2,0)]
        assert reached==set(target)


def trial(vms,replies,p,d,r,late=False):
    plan=extend(d,r) if late else solve_horizon(d,r)
    layers=plan['layers']
    paths=prefixes(signed(d))
    digest=sha256()
    installs=commands=runs=0
    seen=[set() for layer in layers]
    for start in range(2):
        schedule=extra_cases(d,r,layers) if late else cases(d,r,layers)
        for s,receivers,words in schedule:
            k=source(vms[start],p,paths[s])
            runs+=1
            for j,(owner,word) in enumerate(zip(receivers,words)):
                dest=vms[(start+j+1)%2]
                assert s in layers[j][k]
                seen[j].add(k)
                z=0 if owner else s//2
                assert request(dest,3,p+j,owner,z,k)==0
                installs+=1
                digest.update(bytes([start,j,s,k,owner,z,len(word)]))
                for a in word:
                    symbol=request(dest,1,a)
                    assert symbol is not None
                    assert replies[p+j][symbol]==[0 if owner else s%2]
                    digest.update(bytes([a,symbol]))
                    commands+=1
                    s=step(d,s,a)
                k=request(dest,2)
                if j==len(layers)-1:
                    assert k is None
                else:
                    assert k is not None
                assert request(dest,2) is None
    if late:
        assert all(values=={0} for values in seen[:-1])
        assert seen[-1]==set(range(2**d))
    else:
        assert all(values==set(range(len(layer))) for values,layer in zip(seen,layers))
    print('LATE' if late else 'E46',d,r,plan['count'],runs,installs,commands,digest.hexdigest(),flush=True)


def extension(vms,replies):
    # Hold the first cut fixed. All signed pairs must be possible at the
    # second cut. Pool the actual possibilities behind each observed label.
    layers=solve_horizon(3,2)['layers']
    paths=prefixes(signed(3))
    for a,b in (vms,vms[::-1]):
        groups=[set() for _ in range(4)]
        for pair,word in images(3,layers[0][0]):
            codes=set()
            for s in layers[0][0]:
                k=source(a,1,paths[s])
                assert k==0 and request(b,3,1,1,0,k)==0
                for cmd in word:
                    assert replies[1][request(b,1,cmd)]==[0]
                codes.add(request(b,2))
            assert len(codes)==1
            code=codes.pop()
            groups[code].update(pair)
        assert [sorted(g) for g in groups]==layers[1]
        required=set()
        for triple,word in images(3,groups[0]):
            assert request(a,3,2,1,0,0)==0
            for cmd in word:
                assert replies[2][request(a,1,cmd)]==[0]
            assert request(a,2) is None
            required.add(tuple(s%2 for s in triple))
        # What can a forced reuse of the terminal codebook actually return?
        available=set()
        for k in range(4):
            vector=[]
            for z in range(3):
                assert request(b,3,2,0,z,k)==0
                vector.append(replies[2][request(b,1,0)][0])
            available.add(tuple(vector))
        assert len(required)==8 and len(available)==4 and available<required
        print('LIMIT',a.name+b.name,'required',len(required),'available',len(available),
              'missing',*(''.join(map(str,row)) for row in sorted(required-available)))


if __name__=='__main__':
    base=Path(sys.argv[1])
    replies=json.loads((base/'replies.json').read_text())
    with ExitStack() as stack:
        vms=[]
        for key in 'TL':
            vm=VM(base,key)
            stack.callback(vm.stop)
            vms.append(vm)
        pos=0
        for d,r in CASES:
            trial(vms,replies,pos,d,r)
            pos+=r
        extension(vms,replies)
        for d,r in LATE:
            trial(vms,replies,pos,d,r,True)
            pos+=r+1
    print('PASS live finite horizons')
