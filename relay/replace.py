"""Experiment 42. Run from repository root with the QEMU image directory."""
from contextlib import ExitStack, closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
from oracle import predicted
from vm import VM

if not __debug__:
    raise SystemExit("Run without -O")
HERE=Path(__file__).resolve().parent
ZERO='T'+' 00000000'*12


class Worker:
    def __init__(self,path,stage=""):
        self.p=subprocess.Popen([sys.executable,str(HERE/'worker.py'),str(path),stage],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            self.opened=self.read()
        except BaseException:
            self.close()
            raise

    def write(self,value):
        print(json.dumps(value),file=self.p.stdin,flush=True)

    def read(self):
        if not select.select([self.p.stdout],[],[],15)[0]:
            raise TimeoutError(self.p.pid)
        return json.loads(self.p.stdout.readline())

    def propose(self,i,pair,line,stop=None):
        self.write([i,*pair,line,stop])
        return self.read()

    def close(self,kill=False):
        if kill:
            self.p.kill()
        self.p.stdin.close()
        status=self.p.wait(timeout=10)
        self.p.stdout.close()
        assert status==(-9 if kill else 0),status


def acquire(path,epoch,g,rows,standby=None,race=False):
    a=standby or Worker(path)
    assert a.opened==g-int(standby is not None)
    candidates=[a]
    if race:
        candidates.append(Worker(path))
    for w in candidates:
        w.write(epoch)
    replies=[w.read() for w in candidates]
    assert replies.count(None)==int(race)
    active=None
    for w,reply in zip(candidates,replies):
        if reply is None:
            w.close()
        else:
            assert reply==[epoch+1,g,rows[g]]
            active=w
            active.latest=reply[2]
    return active


def install(vm,line):
    if line is None:
        assert vm.ask('0')==ZERO
    else:
        frame=int(''.join(line.split()[-2:]),16)
        assert vm.ask('1'+frame.to_bytes(7,'little').hex())==line


def inspect(path,g,epoch,rows,images):
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('select * from lease').fetchall()==[(epoch,)]
        assert db.execute('select * from events order by id').fetchall()==list(enumerate(rows[1:g+1],1))
        sectors=bytearray(b'\xa5'*4096)
        for n,buf in db.execute('select * from output'):
            assert 0<=n<8 and len(buf)==512
            sectors[n*512:(n+1)*512]=buf
        assert sectors==images[g]
        if g==101:
            assert db.execute('pragma integrity_check').fetchall()==[('ok',)]
            trace=''.join(row+'\n' for row, in db.execute('select reply from events order by id'))
            disk=bytearray(b'\xa5'*(1<<20))
            disk[4096:8192]=sectors
            return sha256(trace.encode()).hexdigest(),sha256(disk).hexdigest()


def trial(path,guests,order,name,seq,mode):
    rows=[None]
    images=[b'\xa5'*4096]
    expected=predicted(seq,lambda r,d:(rows.append(r),images.append(d)))
    epoch=1
    w=acquire(path,0,0,rows)
    vm=guests[order[0]]
    install(vm,w.latest)
    switches=fenced=retries=duplicates=races=0
    for i,pair in enumerate(seq,1):
        replacing=mode in ('planned','grant','granted')
        planned=replacing and i<101
        standby=Worker(path,mode) if planned else None
        command='3%08x%x'%pair
        line=vm.ask(command)
        assert line==rows[i]
        if replacing:
            assert w.propose(i,pair,line)=='commit'
            if planned:
                if mode=='planned':
                    # One candidate already existed before i committed.
                    race=i in (1,49,100)
                    new=acquire(path,epoch,i,rows,standby,race)
                    races+=race
                else:
                    assert standby.opened==i-1
                    standby.write(epoch)
                    assert standby.read()==['paused',mode]
                    standby.close(kill=True)
                    # No acknowledgement. Discover which grant actually persisted.
                    with closing(sqlite3.connect(path)) as db:
                        recovered=db.execute('select epoch from lease').fetchone()[0]
                    assert recovered==epoch+int(mode=='granted')
                    inspect(path,i,recovered,rows,images)
                    assert w.propose(i+1,seq[i],line)==('fenced' if recovered!=epoch else 'invalid')
                    epoch=recovered
                    new=acquire(path,epoch,i,rows)
                epoch+=1
                assert new.p.pid!=w.p.pid
                assert w.propose(i+1,seq[i],rows[i+1])=='fenced'
                fenced+=1
                w.close()
                w=new
                assert w.propose(i+1,seq[i],line)=='invalid'
        else:
            assert w.propose(i,pair,line,mode)==['paused',mode]
            w.close(kill=True)
            g=i if mode=='durable' else i-1
            w=acquire(path,epoch,g,rows)
            epoch+=1
            inspect(path,g,epoch,rows,images)
            if g==i:
                assert w.propose(i,pair,line)=='sequence'
                duplicates+=1
            else:
                install(vm,w.latest)
                again=vm.ask(command)
                assert again==line and w.propose(i,pair,again)=='commit'
                retries+=1
        observed=inspect(path,i,epoch,rows,images)
        if len(order)==2 and i<101:
            assert vm.ask('2')=='EMPTY'
            vm=guests[order[i%2]]
            # After retry the newly committed guest reply is the handoff.
            install(vm,w.latest if replacing or mode=='durable' else line)
            switches+=1
    w.close()
    assert observed==expected
    print('E42',mode,name,order,epoch-1,switches,fenced,races,retries,duplicates,*observed,flush=True)


def run(base):
    with (HERE.parent/'exchange/results.csv').open() as f:
        ref=[(int(r['input'],16),int(r['cmd'])) for r in csv.DictReader(f)]
    assert len(ref)==101
    edges=[((0,0xffffffff,1,0x80000000)[i%4],1) for i in range(101)]
    mixed=[((i*0x9e3779b9+0x73afc518)&0xffffffff,(i//3)%2) for i in range(101)]
    with ExitStack() as stack:
        tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        guests={}
        for key in 'TL':
            guests[key]=VM(base,key)
            stack.callback(guests[key].stop)
        for name,seq in [('reference',ref),('edges',edges),('mixed',mixed)]:
            for order in (['T','L','TL','LT'] if name=='reference' else ['TL','LT']):
                trial(tmp/(name+order),guests,order,name,seq,'planned')
        for mode in ['event','sector1','sector2','durable']:
            trial(tmp/mode,guests,'TL','edges',edges,mode)
        for mode in ['grant','granted']:
            trial(tmp/mode,guests,'LT','mixed',mixed,mode)
    print('PASS experiment 42')


if __name__=='__main__':
    run(Path(sys.argv[1]))
