"""Live journal replacement on distinct host filesystems, with mover crashes."""
from contextlib import ExitStack,closing
import multiprocessing
import os
from pathlib import Path
import signal
import sys
import tempfile

from journal import activate,connect,epoch,export,move,restore,seal,state
from oracle import predicted
from replace import acquire,inspect,install
from vm import VM
from voyage import workloads
from witness import Log

if not __debug__:
    raise SystemExit('Enable assertions')

POINTS=('sealing','sealed','partial','staged','published','activating','active','retired')


def crash(src,dst,e,point,pipe):
    def gate(here):
        if here=='sealed':
            pipe.send('sealed')
            assert pipe.poll(15) and pipe.recv()=='closed'
        if here==point:
            os.kill(os.getpid(),signal.SIGKILL)
    move(src,dst,e,gate)
    raise AssertionError('missed injection')


def shift(src,dst,e,w,i,pair,line,point):
    def fence(here):
        if here=='sealed':
            assert w.propose(i,pair,line)=='fenced'
            w.close()
            with closing(Log(src).db) as db:
                assert epoch(db)==-e
            retired=Log(src)
            assert retired.claim(-e) is None
            retired.db.close()

    if point=='planned':
        move(src,dst,e,fence)
        return
    # Use a fresh interpreter so the mover cannot keep the worker input pipe open.
    ctx=multiprocessing.get_context('spawn')
    parent,child=ctx.Pipe()
    p=ctx.Process(target=crash,args=(src,dst,e,point,child))
    p.start()
    child.close()
    if point!='sealing':
        assert parent.poll(15) and parent.recv()=='sealed'
        fence('sealed')
        parent.send('closed')
    p.join(15)
    assert p.exitcode==-signal.SIGKILL
    p.close()
    parent.close()
    assert src.exists()==(point!='retired')
    if src.exists():
        with closing(connect(src)) as db:
            assert epoch(db)==(e if point=='sealing' else -e)
    assert dst.exists()==(point in POINTS[4:])
    if dst.exists():
        with closing(connect(dst)) as db:
            assert epoch(db)==(e+1 if point in ('active','retired') else -e)
    # Recover with just the two reserved paths and the expected old epoch.
    if point=='sealing':
        move(src,dst,e,fence)
    else:
        move(src,dst,e)


def trial(dirs,vms,mode,name,order,seq):
    rows,images=[None],[b'\xa5'*4096]
    expected=predicted(seq,lambda r,d:(rows.append(r),images.append(d)))
    src=dirs[0]/'j0'
    Log(src).db.close()
    w=acquire(src,0,0,rows)
    install(vms[order[0]],w.latest)
    e=1
    for i,pair in enumerate(seq,1):
        vm=vms[order[(i-1)%len(order)]]
        line=vm.ask('3%08x%x'%pair)
        assert line==rows[i] and w.propose(i,pair,line)=='commit'
        if i==101:
            break
        dst=dirs[i%2]/('j%d'%i)
        assert vm.ask('2')=='EMPTY'
        device=src.stat().st_dev
        shift(src,dst,e,w,i+1,seq[i],rows[i+1],mode)
        assert not src.exists() and device!=dst.stat().st_dev
        inspect(dst,i,e+1,rows,images)
        src=dst
        w=acquire(src,e+1,i,rows)
        e+=2
        assert w.propose(i,pair,line)=='sequence'
        install(vms[order[i%len(order)]],w.latest)
    w.close()
    got=inspect(src,101,e,rows,images)
    assert got==expected
    src.unlink()
    assert all(not list(d.iterdir()) for d in dirs)
    print('E43',mode,name,order,100,0 if mode=='planned' else 100,100,100,*got,flush=True)


def controls(dirs):
    def rejected(fn):
        try:
            fn()
        except ValueError:
            return
        raise AssertionError('accepted bad migration')

    src,dst=dirs[0]/'source',dirs[1]/'dest'
    from witness import report
    log=Log(src)
    assert log.claim(0)==1
    assert log.accept(1,1,7,0,report(1,1,7))=='commit'
    log.db.close()
    rejected(lambda:move(src,dst,2))
    body,digest=export(src,1,'test')
    rejected(lambda:restore(dst,'other',body,digest))
    rejected(lambda:restore(dst,'test',body[:-1],digest))
    rejected(lambda:restore(dst,'test',body+b' ',digest))
    restore(dst,'test',body,digest)
    rejected(lambda:restore(dst,'test',body,digest))
    for sql in ["update events set reply='incorrect'",
                "update output set content=zeroblob(512)",
                "update lease set epoch=8"]:
        with closing(connect(dst)) as db:
            db.execute(sql)
            db.commit()
        rejected(lambda:move(src,dst,1))
        assert src.exists()
        dst.unlink()
        restore(dst,'test',body,digest)
    move(src,dst,1)
    dst.unlink()
    print('CONTROLS 8 rejected')


def run(base):
    with ExitStack() as stack:
        dirs=[Path(stack.enter_context(tempfile.TemporaryDirectory(dir=root)))
              for root in (None,'/dev/shm')]
        assert dirs[0].stat().st_dev!=dirs[1].stat().st_dev
        controls(dirs)
        vms={}
        for key in 'TL':
            vms[key]=VM(base,key)
            stack.callback(vms[key].stop)
        inputs=workloads()
        for name,seq in inputs.items():
            for order in ('TL','LT'):
                trial(dirs,vms,'planned',name,order,seq)
        for point in POINTS:
            trial(dirs,vms,point,'edges','TL',inputs['edges'])
        print('PASS local replacement')


if __name__=='__main__':
    run(Path(sys.argv[1]))
