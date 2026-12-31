"""Paired-guest test. Run from the repository root."""
from hashlib import sha256
from pathlib import Path
import argparse
import stock_cases as stock
import os
import struct
import subprocess
import sys
import tempfile
import zlib

from check import reference
sys.path.insert(0,str(Path("../theseus-csm/integration").resolve()))
from cross import boot
from handoff import IDENTITY, PROGRAM, STALE, record, require, write

SIZE = 512 << 10
PAGE = 4096
CUTS = (32771, 21845, 49153, 16383, 45067, 31013)


def hash_bytes(data):
    return sha256(data).digest()


def slot(g):
    return (g+1)<<20


def checkpoint(g, parent, meta, state, first):
    p = record(g,g,parent,meta,state)
    return p[:224]+bytes([first])+p[225:]


def session(root, name):
    path = root/name
    path.mkdir()
    (path/"program").write_bytes(PROGRAM)
    subprocess.run([root/"ccm","init",path,IDENTITY],check=True)
    return path


def trial(root,first,app=None,launch=boot):
    disk = root/"disk"
    with disk.open("wb") as f:
        f.truncate(8<<20)
    paced = session(root,f"paced{first}")
    continuous = session(root,f"continuous{first}")
    subprocess.run([root/"ccm","run",continuous,"10000"],check=True)
    meta = bytearray(PAGE)
    meta[:8] = stock.TAGS[app] if app else b"ZPIPE001"
    if app:
        meta[352:384] = stock.PINS[app]
        print("fixture",app,"sha256",stock.PINS[app].hex())
        inputs = stock.data_for(app,CUTS)
    meta[8:40] = hash_bytes(bytes(SIZE))
    chunks = []
    for g,n in enumerate(CUTS):
        chunk = inputs[g] if app else (os.urandom(n) if first==0 else (os.urandom(4093)*17)[:n])
        chunks.append(chunk)
        write(disk,slot(g)+(800<<10),chunk)
        struct.pack_into(">I",meta,128+4*g,n)
        meta[160+32*g:192+32*g] = hash_bytes(chunk)
    source = b"".join(chunks)
    expected = stock.expected_for(app,source) if app else reference(Path("build"),source)
    p = checkpoint(0,bytes(32),meta,(paced/"state").read_bytes(),first)
    write(disk,slot(0),p+p+meta)
    result = bytearray()
    with launch(root,1+first) as guests:
        print("start",guests[first].name,"vcpus",1+first)
        if app:
            guests[1].send(stock.TAGS[app].decode(),hash_bytes(expected).hex(),"csm-reference ok")
            print("direct netbsd reference matched host",repr(expected))
        for g,n in enumerate(CUTS):
            actor = guests[(first+g)%2]
            parent = hash_bytes(p)
            if g==0:
                guests[1-first].send(g,parent.hex(),"csm-error wrong owner")
                actor.send(g,"0"*64,"csm-error "+STALE)
            actor.send(g,parent.hex(),f"csm-done {g+1}")
            actor.send(g,parent.hex(),"csm-error "+STALE)
            status = subprocess.run([root/"ccm","resume",paced,"777" if g<5 else "10000"])
            require(status.returncode==(10 if g<5 else 0),"ccm reference")
            with disk.open("rb") as f:
                f.seek(slot(g+1))
                raw = f.read(PAGE*3)
                f.seek(slot(g+1)+(16<<10))
                image = f.read(SIZE) if g<5 else b""
                f.seek(slot(g+1)+(600<<10))
                count = struct.unpack_from(">Q",raw,2*PAGE+72)[0]
                require(count<=128<<10,"bad output size")
                output = f.read(count)
            result.extend(output)
            require(expected.startswith(result),"output prefix changed")
            consumed = sum(CUTS[:g+1])
            if g<5:
                if app:
                    stock.check_trace(app,image)
                require(image[:8]==b"THESEUS1" and
                        struct.unpack_from("<QQQ",image,72)==(consumed,len(result),g+1),"bad frame")
            meta[8:40] = hash_bytes(image)
            meta[40:72] = hash_bytes(output)
            struct.pack_into(">QQQ",meta,72,count,consumed,len(result))
            p = checkpoint(g+1,parent,meta,(paced/"state").read_bytes(),first)
            require(raw==p+p+meta,"checkpoint mismatch")
            print("commit",g+1,actor.name,"consumed",consumed,"emitted",len(result),
                  "state",len(image),"driver v1 -> v2")
    require(result==expected and (app or zlib.decompress(result)==source),"result mismatch")
    require(p[88:224]==(continuous/"state").read_bytes() and p[159]==1,"ccm mismatch")
    if app:
        print("pass:",app,"migrated result",repr(bytes(result)),"matches both references")
    else:
        print("pass: uninterrupted output matched, decompressed all",len(source),"bytes")
    print("pass: wrong owner, wrong parent and replays rejected, ccm 136/136")
    print("stream sha256",hash_bytes(result).hex())


def faults(root):
    # Use real records from the netbsd-first run. Both guests are down.
    disk = root/"disk"
    raw = bytearray(disk.read_bytes())
    checks = []
    for g, offset, error in [(0,800<<10,"wrong input"),
                             (3,(16<<10)+8192,"invalid checkpoint"),
                             (5,PAGE+88,"record mismatch")]:
        parent = hash_bytes(raw[slot(g):slot(g)+PAGE])
        raw[slot(g)+offset] ^= 1
        raw[slot(g+1):slot(g+1)+3*PAGE] = bytes(3*PAGE)
        checks.append((g,parent.hex(),error))
    disk.write_bytes(raw)
    with boot(root,1) as guests:
        for g,digest,error in checks:
            actor = guests[(1+g)%2]
            actor.send(g,digest,"csm-error "+error)
            print(actor.name,"rejected",error,"generation",g)
    require(disk.read_bytes()==raw,"rejection changed disk")
    print("pass: all 8388608 disk bytes unchanged")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock",action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root/"program").write_bytes(PROGRAM)
        subprocess.run(["sh","vm/build.sh",root,"stock" if args.stock else "zpipe"],check=True)
        for first in range(2):
            trial(root,first,("wc","cksum")[first] if args.stock else None)
        faults(root)
