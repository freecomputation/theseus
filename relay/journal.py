"""Experiment 43. One serialized mover, two previously reserved private paths."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from witness import Log


def require(condition):
    if not condition:
        raise ValueError('journal state mismatch')


def connect(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)


def epoch(db):
    rows=db.execute('select epoch from lease').fetchall()
    require(len(rows)==1 and type(rows[0][0]) is int)
    return rows[0][0]


def state(db):
    require(db.execute('pragma integrity_check').fetchall()==[('ok',)])
    rows=db.execute('select id,reply from events order by id').fetchall()
    require([i for i,_ in rows]==list(range(1,len(rows)+1)) and len(rows)<=101)
    sectors=db.execute('select lba,content from output order by lba').fetchall()
    require(all(0<=i<8 and len(buf)==512 for i,buf in sectors))
    return dict(events=[r for _,r in rows],output=[[n,b.hex()] for n,b in sectors])


def seal(src,e,gate):
    require(e>0)
    with closing(connect(src)) as db:
        with db:
            db.execute('begin immediate')
            require(epoch(db) in (e,-e))
            if epoch(db)==e:
                db.execute('update lease set epoch=?',(-e,))
                gate('sealing')
        gate('sealed')
        return state(db)


def rebuild(dest,e,data,gate):
    # Reinsert logical records into a new database, without copying SQLite pages.
    require(not dest.exists() and e>0)
    with closing(Log(dest).db) as db:
        with db:
            db.execute('begin immediate')
            db.execute('update lease set epoch=?',(-e,))
            db.executemany('insert into events values(?,?)',enumerate(data['events'],1))
            gate('partial')
            db.executemany('insert into output values(?,?)',
                           [(k,bytes.fromhex(v)) for k,v in data['output']])
        gate('staged')


def activate(dest,e,data,gate):
    with closing(connect(dest)) as db:
        with db:
            db.execute('begin immediate')
            require(epoch(db) in (-e,e+1) and state(db)==data)
            if epoch(db)==-e:
                db.execute('update lease set epoch=?',(e+1,))
                gate('activating')
        gate('active')


def move(src,dst,e,gate=lambda _:None):
    # No client request or fresh worker until this operation returns.
    # Only the private scratch file may be discarded after an interruption.
    stage=dst.with_suffix('.partial')
    require(len({src,dst,stage})==3 and e>0)
    if not src.exists():
        with closing(connect(dst)) as db:
            require(epoch(db)==e+1)
            state(db)
        return
    if dst.exists():
        with closing(connect(src)) as db:
            require(epoch(db)==-e)
    data=seal(src,e,gate)
    if not dst.exists():
        if stage.exists():
            with closing(connect(stage)) as db:
                db.execute('pragma schema_version').fetchone()
            stage.unlink()
        rebuild(stage,e,data,gate)
        stage.rename(dst)
        gate('published')
    activate(dst,e,data,gate)
    # No more access by pathname to the retiring SQLite file. A worker
    # with an open handle has already been fenced by the committed seal.
    src.unlink()
    gate('retired')


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def export(src,e,name):
    data=seal(src,e,lambda _:None)
    body=encode([1,name,e,data])
    return body,sha256(body).hexdigest()


def restore(dst,name,body,digest):
    require(sha256(body).hexdigest()==digest)
    version,tag,e,data=json.loads(body)
    require(version==1 and tag==name and type(e) is int and e>0)
    rebuild(dst,e,data,lambda _:None)
    activate(dst,e,data,lambda _:None)
    return e+1
