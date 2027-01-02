"""Replay all exchanges independently of the guest drivers and store implementation."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys
from collections import Counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'future'))
import audit  # Independent E48 transition, closed-form arithmetic, rank intervals.

ZERO=(0,0,0,0,0)  # profile, completed, cursor, stream, device


def need(ok, *why):
    if not ok:
        raise ValueError(why)


def label(state):
    p,g,c,s,d=state
    if not g:
        return '000000000000'
    return '%012x' % ((audit.encode(p,g,c,s)+1)*2+d)


def status(state):
    _,g,c,s,d=state
    if not g:
        return 'READY 0'
    core=(4003,6,1,0) if g==101 else (40*g,4,0,1001-10*g)
    return 'R'+''.join(f' {v:08x}' for v in (g,*core,1,*audit.SUMS[g],s,c))+f' {d}'


def advance(before, x, b):
    p,g,c,s,d=before
    need(g<101 and b in (0,1) and 0<=x<=0xffffffff,'request')
    install='00' if g==0 else '10%016x'%audit.encode(p,g,c,s)
    continuation, reply=audit.step((p,g,c,s),x,b)
    wire=[[install,'OK'],['2%08x%x'%(x,b),reply]]
    if continuation is None:
        s,c=(int(v,16) for v in reply.split()[-2:])
        continuation=(0,101,c,s)
    else:
        rank=audit.encode(*continuation)
        wire.append(['3','K %08x %08x'%(rank>>32,rank&0xffffffff)])
    after=(*continuation,d^(x&1))
    need(reply==status(after)[:-2], 'report')
    return after,wire


def check_failures(rows):
    expected=[]
    states=[ZERO]
    wires=[]
    rng=Random(48001)
    winners=Counter()
    for i in range(1,102):
        after,wire=advance(states[-1],rng.getrandbits(32),rng.randrange(2))
        decisions=rows[i-1][-1]
        need(sorted(decisions)==['committed','stale'],'double commit',i)
        winners['TL'[decisions.index('committed')]]+=1
        expected.append(['race',i,label(states[-1]),[wire,wire],label(after),decisions])
        states.append(after)
        wires.append(wire)

    for who in 'TL':
        for x,y in [(0,0),(1,32)]:
            first,one=advance(ZERO,x,0)
            second,two=advance(first,y,0)
            expected.append(['collision',who,one+two,label(second),status(second)])
        for j in range(43):
            key=((1<<36)+(1<<35)+100)^(1<<j)
            state=(*audit.decode(0,(key>>1)-1),key%2)
            after,wire=advance(state,0,0)
            expected.append(['neighbor',who,j,label(state),status(state),wire,label(after)])

    def batch(kind,indices):
        for who in 'TL':
            for stage in ('staged','renamed','synced'):
                for i in indices:
                    old,new=states[i-1:i+1]
                    before=stage=='staged'
                    seen=old if before else new
                    b=[['2000000000','INVALID']]
                    if before:
                        b+=wires[i-1]
                    if i<101:
                        b+=wires[i]
                    expected.append([kind,who,stage,i,label(old),wires[i-1],label(new),
                                     label(seen),status(seen),b,
                                     ['committed' if before else 'cached',status(new)],
                                     label(states[min(101,i+1)])])
    batch('paired',range(1,102))
    for i in (1,67,101):
        batch('cold',[i])
    need(len(rows)==len(expected)==815,'incorrect number of trials')
    for n,(actual,want) in enumerate(zip(rows,expected),1):
        need(actual==want,'trial',n,actual[:4],want[:4])
    return winners


def replay(state,wire):
    pos=0
    while pos<len(wire):
        cmd=wire[pos+1][0]
        state,expected=advance(state,int(cmd[1:9],16),int(cmd[-1],16))
        need(wire[pos:pos+len(expected)]==expected,'unexpected guest exchange',pos)
        pos+=len(expected)
    return state


def check_transfer(source,dest,channel):
    need((len(source),len(dest),len(channel))==(24,48,144),'counts')
    pairs={i:[] for i in range(12)}
    for n,row in enumerate(source):
        _,_,_,pair,key,wire=row
        state=replay(ZERO,wire)
        need(2<=state[1]<=100 and row==['send',n,'TL'[n%2],pair,label(state),wire],'prefix',n)
        pairs[pair].append(state)
        need(channel[6*n:6*n+6].hex()==key,'transferred bytes',n)
        read,finish=dest[2*n:2*n+2]
        who='LT'[n%2]
        need(read==['status',n,who,key,status(state)],'initial status',n)
        final=replay(state,finish[-1])
        need(final[1]==101 and finish==['finish',n,who,label(final),finish[-1]],'suffix',n)
    for a,b in pairs.values():
        need(a[:4]==b[:4] and a[4]!=b[4],'not a separating pair')
    return sum(x[0][1]*2 for x in pairs.values())


def verify(folder):
    def read(name):
        path=folder/name
        data=path.read_bytes() if path.exists() else gzip.decompress((folder/(name+'.gz')).read_bytes())
        print(name,len(data),'bytes, SHA-256',sha256(data).hexdigest())
        if name=='heads.bin':
            return data
        need(data.endswith(b'\n'),'missing newline')
        return [json.loads(line) for line in data.splitlines()]

    faults=read('faults.jsonl')
    source=read('source.jsonl')
    dest=read('destination.jsonl')
    channel=read('heads.bin')
    wins=check_failures(faults)
    steps=check_transfer(source,dest,channel)
    print('101 races, one winner each. T proposals won',wins['T'],'and L proposals won',wins['L'])
    print('606 paired and 18 cold crashes. 208 retries committed, 416 recovered receipts.')
    print('Two colliding Full histories on each kernel. All 43 single-bit changes visible on both.')
    print('24 cross-job transfers, 12 separating pairs, 144 application bytes.')
    print('Replayed',steps,'prefix and',2424-steps,'suffix requests. All statuses and halts match.')
    bad=bytearray(channel)
    bad[5]^=1
    changed=dest.copy()
    changed[0]=dest[0][:-1]+['incorrect']
    double=faults.copy()
    double[0]=faults[0][:-1]+[['committed','committed']]
    for fn,args in [(check_failures,(double,)),(check_failures,(faults[:-1],)),
                    (check_transfer,(source,dest,bad)),(check_transfer,(source,changed,channel))]:
        try:
            fn(*args)
        except ValueError:
            continue
        raise RuntimeError('accepted a deliberately altered record')
    print('Double winner, omitted trial, flipped transfer bit and invented status all rejected.')


if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'evidence')
