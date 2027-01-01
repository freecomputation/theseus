"""Live reproducibility runner. From the Theseus root: python3 relay/test.py DIR"""
import csv
from contextlib import ExitStack
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys
import tempfile

from vm import VM
from witness import Log, frame, report

if not __debug__:
    raise SystemExit('Enable assertions')
BASE=Path(sys.argv[1])
REF=list(csv.DictReader(open('exchange/results.csv')))
assert len(REF)==101
requests=[(int(r['input'],16),int(r['cmd'])) for r in REF]


def le(w):
    return w.to_bytes(7,'little').hex()


def probe(vm,w,last,expected):
    response=vm.ask('6%02x'%last+le(w)).split()
    assert response[0]=='P'
    got=[int(x,16) for x in response[2:]]
    assert got==expected,(w,last,got,expected)
    return int(response[1],16)


def inspect(vm):
    mask=lambda k: 1<<(k-1)
    g,c,s=1,1,requests[0][0]
    w=frame(g,c,s)
    hist={}
    for n in range(3):
        for bits in combinations(range(1,50),n):
            v=w
            for i in bits:
                v^=mask(i)
            cost=probe(vm,v,3,[] if n==2 else [g,c,s])
            if n<2:
                assert cost==48+int(n==1 and 3 not in bits)
            hist[n,cost]=hist.get((n,cost),0)+1
    # Even rank 254, zero stream. Corrupt index bit 8 and phase.
    g,c=next((g,c) for g in range(2,101,2) for c in range(8)
             if frame(g,c,0)>>38&511==254)
    assert probe(vm,frame(g,c,0)^mask(47)^mask(49),3,[])==17
    print('E37 masks=1226 counts_by_flips_and_reads=',sorted(hist.items()),
          'witness=17 generation',g,'cursor',c)
    totals=[0]*4
    for phase,hot in enumerate((3,17,31)):
        costs=[0]*4
        for i,r in enumerate(REF[:100]):
            g,c,s=int(r['generation']),int(r['next']),int(r['stream'],16)
            v=frame(g,c,s)
            k=[0,hot,0,hot,0,hot,0,2,0,0][i%10]
            if k:
                v^=mask(k)
            for a,last in enumerate((3,17,31,hot)):
                costs[a]+=probe(vm,v,last,[g,c,s])
        assert costs[phase]==costs[3]==4810
        print('E38 hot',hot,'costs',costs)
        totals=[x+y for x,y in zip(totals,costs)]
    assert totals==[14490]*3+[14430]
    print('E38 totals',totals)


def wire(line):
    return int(''.join(line.split()[-2:]),16)


def send(vm,i,op=3):
    x,cmd=requests[i-1]
    return vm.ask('%x%08x%x'%(op,x,cmd))


def install(vm,log):
    if log.g:
        latest=log.db.execute('select reply from events where id=?',(log.g,)).fetchone()[0]
        reply=vm.ask('1'+le(wire(latest)))
        assert reply==latest
    else:
        assert vm.ask('0')==report(0,0,0)


def baseline(vm,original=True):
    assert vm.ask('0')==report(0,0,0)
    replies=[]
    for i,r in enumerate(REF,1):
        line=send(vm,i)
        fields=[int(x,16) for x in line.split()[1:11]]
        assert not original or fields==[int(r[k],16 if k=='stream' else 10) for k in
                       ('generation','steps','pc','halt','r0','r1','r2','r3','stream','next')]
        assert line==report(i,fields[-1],fields[-2])
        replies.append(line)
    return replies


def finish(log,ref,expected_disk):
    rows=[r[0] for r in log.db.execute('select reply from events order by id')]
    assert rows==ref
    image=log.image()
    assert image==expected_disk
    return sha256(('\n'.join(rows)+'\n').encode()).hexdigest(),image


# Independent final-sector construction from the last writer to each LBA.
def disk_of(ref):
    from struct import pack
    disk=bytearray([0xa5])*(1<<20)
    done=set()
    for i in reversed(range(len(ref))):
        x,cmd=requests[i]
        a=[int(v,16) for v in ref[i].split()[1:]]
        for offset in range(cmd+1):
            sector=(a[9]-1-offset)%8
            if sector in done:
                continue
            done.add(sector)
            w=((i+1)*0x01010101 ^ a[6] ^ a[8] ^ x ^ sector*0x9e3779b9)&0xffffffff
            for n in range(128):
                start=(8+sector)*512+4*n
                disk[start:start+4]=pack('<I',w^n)
                w=(w*2)%2**32+w//2**31
    return sha256(disk).hexdigest()


def trial(path,ref,guests,mode,cut=0):
    log=Log(path)
    owner=guests[0]
    epoch=log.claim()
    install(owner,log)
    changes=0
    for i,(x,cmd) in enumerate(requests,1):
        if i==cut and mode=='false':
            assert log.accept(epoch,i+1,x,cmd,ref[i-1])=='sequence'
            before=log.image()
            bad=send(owner,i,4)
            words=[int(k,16) for k in bad.split()[1:]]
            assert bad==report(words[0],words[9],words[8]) and bad!=ref[i-1]
            assert log.accept(epoch,i,x,cmd,bad)=='invalid'
            assert log.accept(epoch,i,x,cmd,bad[:12])=='invalid'
            assert log.accept(epoch,i,x,cmd,ref[i-2])=='invalid'
            assert log.image()==before and log.g==i-1
            owner=guests[1]
            epoch=log.claim()
            install(owner,log)
        if i==cut and mode=='mid':
            try:
                send(owner,i,5)
            except EOFError:
                assert owner.buf==b'T 000'
                assert owner.p.wait(timeout=5)==0
            else:
                raise AssertionError('kernel survived triple fault')
            log.db.close()
            log=Log(path)
            assert log.g==i-1
            owner=guests[1]
            epoch=log.claim()
            install(owner,log)
        proposed=send(owner,i)
        if i==cut and mode=='before':
            owner.stop()
            old=epoch
            log.db.close()
            log=Log(path)
            epoch=log.claim()
            assert log.accept(old,i,x,cmd,proposed)=='fenced'
            owner=guests[1]
            install(owner,log)
            proposed=send(owner,i)
        assert log.accept(epoch,i,x,cmd,proposed)=='commit'
        if i==cut and mode=='after':
            owner.stop()
            log.db.close()
            log=Log(path)
            assert log.g==i
            epoch=log.claim()
            assert log.accept(epoch,i,x,cmd,proposed)=='sequence'
            owner=guests[1]
            if i<101:
                install(owner,log)
        if mode.startswith('alternate') and i<101:
            assert owner.ask('2')=='EMPTY'
            epoch=log.claim()
            owner=guests[1] if owner is guests[0] else guests[0]
            install(owner,log)
            changes+=1
    h,disk=finish(log,ref,disk_of(ref))
    log.db.close()
    print('TRIAL',mode,guests[0].name+guests[1].name,'cut',cut,'changes',changes,
          'commits 101',h,disk)


with ExitStack() as stack:
    def start(name):
        v=VM(BASE,name)
        stack.callback(v.stop)
        return v
    temp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
    t,l=start('T'),start('L')
    inspect(t)
    ref=baseline(t)
    assert baseline(l)==ref
    assert disk_of(ref)=='c41e93aef16520e0ad23585df1ebd703be67f2914da547ce19fcb1029e28a299'
    print('BASELINES 101 reports each, both match exchange/results.csv')
    for vm in (t,l):
        w=wire(ref[0])
        for k in range(49):
            assert vm.ask('1'+le(w^(1<<k)))==ref[0]
        for i,j in combinations(range(49),2):
            assert vm.ask('1'+le(w^(1<<i)^(1<<j)))=='INVALID'
        print('WIRE',vm.name,'49 corrected 1176 rejected')
    for a,b in [(t,l),(l,t)]:
        for cut in (1,2,49,100,101):
            trial(temp/('false'+a.name+str(cut)),ref,[a,b],'false',cut)
    # A new source kernel for every crash. Linux remains available.
    for mode in ('mid','before','after'):
        for cut in (range(1,102) if mode=="mid" else (1,2,49,50,99,100,101)):
            source=start('T')
            trial(temp/(mode+str(cut)),ref,[source,l],mode,cut)
            source.stop()
    for a,b in [(t,l),(l,t)]:
        trial(temp/('alt'+a.name),ref,[a,b],'alternate')
    for name,seq in [('edges', [((0,0xffffffff,1,0x80000000)[i%4],1) for i in range(101)]),
                     ('mixed', [((i*0x9e3779b9+0x73afc518)&0xffffffff,(i//3)%2) for i in range(101)])]:
        requests[:]=seq
        ref=baseline(l,False)
        assert baseline(t,False)==ref
        for a,b in [(t,l),(l,t)]:
            trial(temp/(name+a.name),ref,[a,b],'alternate-'+name)
    print('PASS experiments 37-41')
