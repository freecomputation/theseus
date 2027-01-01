"""Exercise the generated label interfaces on two separate QEMU machines."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys
from models import samples
from compile44 import solve,prefixes
from chain import solve_chain

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'relay'))
from vm import VM

if not __debug__:
    raise SystemExit('Enable assertions')


def request(vm,op,*args):
    text=vm.ask(str(op)+''.join('%02x'%v for v in args))
    if text=='INVALID':
        return None
    assert text.startswith('R ')
    return int(text[2:],16)


def source(vm,p,word):
    assert request(vm,0,p)==0
    for a in word:
        assert request(vm,1,a)==0
    k=request(vm,2)
    assert k is not None and request(vm,2) is None
    return k


def trial(vms,p,name,m,labels,replies):
    paths=prefixes(m)
    receivers=m['receivers']
    sent=steps=refused=0
    digest=sha256()
    def take(v,r,s,k):
        z=receivers[r]['side'][s]
        assert request(v,3,p,r,z,k)==0
        digest.update(bytes([r,z,k]))
    def command(v,r,s,a):
        nonlocal steps
        t,out=m['steps'][s][a]
        symbol=request(v,1,a)
        assert symbol is not None and replies[symbol]==[out[c] for c in receivers[r]['mask']]
        digest.update(bytes([s,r,a,symbol]))
        steps+=1
        return t
    for v in vms:
        for triple in [(255,0,0),(0,255,0),(0,0,255)]:
            assert request(v,3,p,*triple) is None and request(v,1,0) is None
            refused+=1
    for a,b in [vms,vms[::-1]]:
        for s,path in paths.items():
            for r in range(len(receivers)):
                for cmd in range(len(m['commands'])):
                    k=source(a,p,path)
                    assert s in labels[k]
                    take(b,r,s,k)
                    sent+=1
                    nxt=command(b,r,s,cmd)
                    out=request(b,2)
                    if p%2:
                        assert out is not None and nxt in labels[out]
                    else:
                        assert out is None
                        refused+=1
        if p%2:
            # One uninterrupted sequence. The outgoing guest's actual
            # label is the only history delivered beyond the declared side.
            s=m['start']
            k=source(a,p,[])
            for i in range(512):
                assert s in labels[k]
                r=(i//5+i*i+i)%len(receivers)
                take(b,r,s,k)
                sent+=1
                for j in range(i%4):
                    cmd=(i*7+i//4+j)%len(m['commands'])
                    s=command(b,r,s,cmd)
                k=request(b,2)
                assert k is not None and s in labels[k]
                a,b=b,a
    print('PROFILE',name,'chain' if p%2 else 'once',len(labels),sent,steps,refused,digest.hexdigest())


def collision(vms,m,replies):
    # The H installation sees the same two-bit label at both cuts.
    # Try every possible valid two-bit second label after the common PUSH0.
    for a,b in [vms,vms[::-1]]:
        records=[]
        for s in (0,2):
            k=source(a,2,prefixes(m)[s])
            assert request(b,3,2,1,0,k)==0
            h=replies[request(b,1,0)]
            assert request(b,2) is None
            records.append((k,h))
        assert records[0]==records[1]
        outputs=[]
        for k in range(4):
            assert request(a,3,2,0,0,k)==0
            outputs.append(replies[request(a,1,3)][0])
        assert set(outputs)=={0,1}
        assert all(any(o!=truth for truth in [0,1]) for o in outputs)
        # With the repeatable profile the same experiment succeeds.
        actual=[]
        for s in (0,2):
            k=source(a,3,prefixes(m)[s])
            assert request(b,3,3,1,0,k)==0
            assert request(b,1,0) is not None
            k=request(b,2)
            assert request(a,3,3,0,0,k)==0
            actual.append(REPLIES[3][request(a,1,3)][0])
        assert actual==[0,1]
        print('COLLISION',a.name+b.name,'shared',records[0][0],'options',outputs,'required',actual)


if __name__=='__main__':
    base=Path(sys.argv[1])
    REPLIES=json.loads((base/'replies.json').read_text())
    with ExitStack() as stack:
        guests=[]
        for osname in 'TL':
            v=VM(base,osname)
            stack.callback(v.stop)
            guests.append(v)
        for j,(name,m) in enumerate(samples().items()):
            cert=solve(m)
            once=[[s for s,c in enumerate(cert['codes']) if c==i] for i in range(cert['count'])]
            trial(guests,2*j,name,m,once,REPLIES[2*j])
            trial(guests,2*j+1,name,m,solve_chain(m,cert)['blocks'],REPLIES[2*j+1])
        collision(guests,samples()['shift'],REPLIES[2])
        print('PASS live contracts')
