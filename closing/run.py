"""Exercise Full plus a visible toggle register under process failures and retries."""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import record as rec
from record import check

ROOT = Path(__file__).resolve().parents[1]
# The guest driver prepends relay/ to import vm. Restore our own module
# search path before loading sibling tools (relay also has a verify.py).
_search = sys.path[:]
try:
    sys.path.insert(0, str(ROOT/'future'))
    import live
finally:
    sys.path[:] = _search

ZERO = bytes(6)
OTHER = {'T':'L', 'L':'T'}
PROGRAM = [sys.executable,'-B','-S',str(ROOT/'closing/record.py')]


def emit(out, *values):
    print(json.dumps(values, separators=(',',':')), file=out, flush=True)


@contextmanager
def boot(base, who):
    vm = live.VM(base,who)
    try:
        yield vm
    finally:
        vm.stop()
        check(vm.p.poll() is not None, 'guest failed to stop')


def ask(vm, wire, cmd):
    reply = vm.ask(cmd)
    wire.append([cmd, reply])
    return reply


def proposal(vm, wire, data, pair):
    """The guest computes the reply and nonterminal rank. The register is at the sink."""
    g, k, _, _, d = rec.parse(data)
    check(g < 101, 'past halt')
    check(ask(vm, wire, '00' if not g else f'10{k:016x}')=='OK','install')
    x,b = pair
    reply = ask(vm, wire, '2%08x%x' % (x,b))
    fields = reply.split()
    check(len(fields)==11 and fields[0]=='R' and int(fields[1],16)==g+1,reply)
    if g < 100:
        label = ask(vm, wire, '3')
        check(label.startswith('K '),label)
        rank = int(label[2:].replace(' ',''),16)
    else:
        # Terminal states cannot be exported by the original guest.
        s,c = map(lambda t:int(t,16),fields[-2:])
        rank = rec.END + ((c-101)%8 << 32) + s
    new = rec.pack(rank, d ^ (x & 1))
    check(rec.status(new)==reply+' '+str(d ^ (x & 1)), 'inconsistent output')
    return new


def request(vm, wire, folder, i, pair):
    old = rec.load(folder)
    g = rec.parse(old)[0]
    if i == g and g:
        return 'cached', rec.status(old)
    if i != g+1 or i>101:
        return 'refused', None
    new = proposal(vm,wire,old,pair)
    result = rec.publish(folder,old,new)
    return result, rec.status(new) if result=='committed' else None


def worker(folder, old, new, point):
    return subprocess.Popen(PROGRAM+[str(folder),old.hex(),new.hex(),point],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def kill_at(folder, old, new, point):
    p = worker(folder,old,new,point)
    output,_ = p.communicate(timeout=15)
    check(p.returncode == -signal.SIGKILL and output=='','kill',p.returncode,output)


def replace_store(root, folder):
    """Discard the whole application directory, including possible staging debris."""
    payload = rec.load(folder)
    shutil.rmtree(folder)
    rec.install(root/'recovered',payload)
    # No request, input or sequence number is given to this new process.
    result = subprocess.check_output(PROGRAM+[str(root/'recovered')],text=True,timeout=10)
    return root/'recovered',payload,result.strip()


def fault(out, base, guests, who, point, i, old, pair, following):
    dest = OTHER[who]
    a,b = [],[]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root/'source'
        rec.install(folder,old)
        with ExitStack() as src:
            vm = guests[who] if guests else src.enter_context(boot(base,who))
            new = proposal(vm,a,old,pair)
            kill_at(folder,old,new,point)
        # In cold cases the source has exited before the next boot.
        restored,seen,report = replace_store(root,folder)
        check(seen == (old if point=='staged' else new) and report==rec.status(seen), point)
        with ExitStack() as dst:
            vm = guests[dest] if guests else dst.enter_context(boot(base,dest))
            check(ask(vm,b,'2000000000')=='INVALID','residual active owner')
            reply = request(vm,b,restored,i,pair)
            check(reply==('committed' if point=='staged' else 'cached',rec.status(new)),reply)
            check(request(vm,b,restored,i,pair)==('cached',rec.status(new)),'duplicate')
            check(request(vm,b,restored,i-1,pair)==('refused',None),'old')
            check(request(vm,b,restored,i+2,pair)==('refused',None),'gap')
            check(rec.load(restored)==new,'recovered state')
            if i<101:
                check(request(vm,b,restored,i+1,following)[0]=='committed','successor step')
            else:
                check(request(vm,b,restored,i+1,(0,0))==('refused',None),'halt')
            last = rec.load(restored)
        emit(out,'paired' if guests else 'cold',who,point,i,old.hex(),a,new.hex(),
             seen.hex(),report,b,reply,last.hex())
        return new


def race(out,guests,seq):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/'race'
        rec.install(folder,ZERO)
        previous = None
        for i,pair in enumerate(seq,1):
            old = rec.load(folder)
            wire = [[],[]]
            proposals = [proposal(guests[w],log,old,pair) for w,log in zip('TL',wire)]
            check(proposals[0]==proposals[1],i)
            writers = [worker(folder,old,k,'race') for k in proposals]
            try:
                for p in writers:
                    check(p.stdout.readline().strip()=='ready','race setup')
                for p in writers:
                    print('go',file=p.stdin,flush=True)
                outcomes = [p.communicate(timeout=10)[0].strip() for p in writers]
                check(all(p.returncode==0 for p in writers),'race process')
            finally:
                for p in writers:
                    if p.poll() is None:
                        p.kill()
                    p.wait()
            check(sorted(outcomes)==['committed','stale'],outcomes)
            if previous:
                check(rec.publish(folder,*previous)=='stale','rollback')
            check(rec.load(folder)==proposals[0])
            emit(out,'race',i,old.hex(),wire,proposals[0].hex(),outcomes)
            previous = old,proposals[0]


def witnesses(out, guests):
    # One concrete pair of prefixes with equal reports at g=2 and opposite devices.
    for who,vm in guests.items():
        heads=[]
        for prefix in [[(0,0),(0,0)],[(1,0),(32,0)]]:
            head = ZERO
            wire = []
            for req in prefix:
                head = proposal(vm,wire,head,req)
            heads.append(head)
            emit(out,'collision',who,wire,head.hex(),rec.status(head))
        check(int.from_bytes(heads[0],'big') ^ int.from_bytes(heads[1],'big') == 1)
        # All one-bit neighbors are legal here. Every changed status is observable.
        start = (1<<36) + (1<<35) + 100
        for j in range(43):
            wire=[]
            data=(start ^ (1<<j)).to_bytes(6,'big')
            check(rec.status(data)!=rec.status(start.to_bytes(6,'big')))
            new=proposal(vm,wire,data,(0,0))
            emit(out,'neighbor',who,j,data.hex(),rec.status(data),wire,new.hex())


def run(base, path):
    seq = next(live.sequences())[1]
    with path.open('x') as out:
        with boot(base,'T') as t, boot(base,'L') as l:
            guests={'T':t,'L':l}
            race(out,guests,seq)
            witnesses(out,guests)
            for who in 'TL':
                for point in rec.POINTS:
                    old=ZERO
                    for i,pair in enumerate(seq,1):
                        old=fault(out,base,guests,who,point,i,old,pair,seq[i%101])
                    print('paired',who,point,'101 requests OK',flush=True)
        for i in (1,67,101):
            state=ZERO
            # Construct the starting checkpoint from an independently replayed prefix.
            d = 0
            for j,(_,rank) in enumerate(live.expected(seq[:i-1],0)):
                d ^= seq[j][0]&1
                state=rec.pack(rank,d)
            for who in 'TL':
                for point in rec.POINTS:
                    fault(out,base,None,who,point,i,state,seq[i-1],seq[i%101])
            print('cold request',i,'both directions, three kill points OK',flush=True)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
