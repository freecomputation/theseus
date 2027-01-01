"""Two separate jobs. The successor executes only future commands."""
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
import csv
import json
import sys
import tempfile
from journal import connect,epoch,export,restore,state
from replace import Worker,install,inspect
from oracle import predicted
from vm import VM

if not __debug__:
    raise SystemExit('Enable assertions')


def workloads():
    with (Path(__file__).resolve().parents[1]/'exchange/results.csv').open() as f:
        ref=[(int(r['input'],16),int(r['cmd'])) for r in csv.DictReader(f)]
    assert len(ref)==101
    return dict(reference=ref,
                edges=[((0,0xffffffff,1,0x80000000)[i%4],1) for i in range(101)],
                mixed=[((i*0x9e3779b9+0x73afc518)&0xffffffff,(i//3)%2) for i in range(101)])


def execute(path,vm,inputs):
    with closing(connect(path)) as db:
        e=epoch(db)
    w=Worker(path)
    w.write(e)
    token,g,last=w.read()
    assert token==e+1 and g==w.opened
    install(vm,last)
    try:
        for n,x,cmd in inputs:
            assert n==g+1
            line=vm.ask('3%08x%x'%(x,cmd))
            assert w.propose(n,(x,cmd),line)=='commit'
            g=n
    finally:
        w.close()
    return token


def voyage(role,base,transfer):
    from witness import Log
    boot=sha256(Path('/proc/sys/kernel/random/boot_id').read_bytes()).hexdigest()
    source=role=='depart'
    assert source or role=='arrive'
    if source:
        transfer.mkdir()
        manifest={'boot':boot,'digests':{}}
    else:
        manifest=json.loads((transfer/'manifest').read_text())
        assert boot!=manifest['boot']
        print('DISTINCT runner boot verified')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        with ExitStack() as stack:
            guests={}
            for key in 'TL':
                guests[key]=VM(base,key)
                stack.callback(guests[key].stop)
            for (name,seq),cut in zip(workloads().items(),(1,50,100)):
                for order in ('TL','LT'):
                    tag=name+order
                    path=root/tag
                    payload=transfer/tag
                    if source:
                        Log(path).db.close()
                        token=execute(path,guests[order[0]],[(i,*seq[i-1]) for i in range(1,cut+1)])
                        body,digest=export(path,token,tag)
                        payload.write_bytes(body)
                        assert sha256(payload.read_bytes()).hexdigest()==digest
                        manifest['digests'][tag]=digest
                        path.unlink()
                        print('DEPART',tag,cut,len(body),digest)
                    else:
                        restore(path,tag,payload.read_bytes(),manifest['digests'][tag])
                        payload.unlink()
                        token=execute(path,guests[order[1]],[(i,*seq[i-1]) for i in range(cut+1,102)])
                        # Reference replay runs only after all live requests for this case.
                        rows,images=[None],[None]
                        expected=predicted(seq,lambda r,d:(rows.append(r),images.append(d)))
                        got=inspect(path,101,token,rows,images)
                        assert got==expected
                        print('ARRIVE',tag,cut,101-cut,*got)
        if source:
            assert not list(root.iterdir())
            (transfer/'manifest').write_text(json.dumps(manifest))
            print('PASS departure: source databases removed, workers and guests stopped')
        else:
            print('PASS arrival: six cross-runner continuations')


if __name__=='__main__':
    voyage(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
