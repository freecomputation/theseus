"""Each guest must exit and lose its scratch disk before the next one boots."""
from pathlib import Path
import struct
import subprocess
import tempfile

from trial import (CUTS, PAGE, SIZE, PROGRAM, checkpoint, hash_bytes,
                   require, session, slot, stock, write)
from cross import Guest


def run_guest(root, g, parent):
    name = ("linux", "netbsd")[g % 2]
    guest = Guest(root,name,1)
    try:
        guest.expect("csm-ready "+name,150)
        guest.send(g,parent.hex(),f"csm-done {g+1}")
        require(guest.p.poll() is None,"unexpected early shutdown")
    finally:
        guest.close()
    require(guest.p.returncode != 0,"expected a forced teardown")
    print("retired",name,"after commit",g+1,"qemu exit",guest.p.returncode)


def run(root):
    disk = root/"disk"
    paced,continuous = session(root,"paced"),session(root,"continuous")
    subprocess.run([root/"ccm","run",continuous,"10000"],check=True)
    name = "cksum"
    chunks = stock.data_for(name,CUTS)
    meta = bytearray(PAGE)
    meta[:8] = stock.TAGS[name]
    meta[352:384] = stock.PINS[name]
    frame = bytes(SIZE)
    meta[8:40] = hash_bytes(frame)
    for i,block in enumerate(chunks):
        struct.pack_into(">I",meta,128+4*i,len(block))
        meta[160+32*i:192+32*i] = hash_bytes(block)
    p = checkpoint(0,bytes(32),meta,(paced/"state").read_bytes(),0)
    print("fixture",name,"sha256",stock.PINS[name].hex())
    result = b""
    for g,block in enumerate(chunks):
        with disk.open("xb") as f:
            f.truncate(8<<20)
        write(disk,slot(g),p+p+meta)
        write(disk,slot(g)+(16<<10),frame)
        write(disk,slot(g)+(800<<10),block)
        parent = hash_bytes(p)
        run_guest(root,g,parent)
        # Only read published results after the QEMU process is gone.
        raw = disk.read_bytes()
        disk.unlink()
        require(raw[slot(g):slot(g)+3*PAGE]==p+p+meta,"parent changed")
        s = slot(g+1)
        frame = raw[s+(16<<10):s+(16<<10)+SIZE] if g<5 else b""
        count = struct.unpack_from(">Q",raw,s+2*PAGE+72)[0]
        require((g<5 and count==0) or (g==5 and 0<count<128),"unexpected output")
        output = raw[s+(600<<10):s+(600<<10)+count]
        result += output
        if g<5:
            stock.check_trace(name,frame)
            require(frame[:8]==b"THESEUS1" and struct.unpack_from("<QQQ",frame,72)==
                    (sum(CUTS[:g+1]),0,g+1),"invalid saved state")
        meta[8:40] = hash_bytes(frame)
        meta[40:72] = hash_bytes(output)
        struct.pack_into(">QQQ",meta,72,count,sum(CUTS[:g+1]),len(result))
        status = subprocess.run([root/"ccm","resume",paced,"777" if g<5 else "10000"])
        require(status.returncode==(10 if g<5 else 0),"reference status")
        p = checkpoint(g+1,parent,meta,(paced/"state").read_bytes(),0)
        require(raw[s:s+3*PAGE]==p+p+meta,"published state mismatch")
        print("removed disk and verified generation",g+1,"input bytes",len(block),
              "image bytes",len(frame))
        del raw
    require(result==stock.expected_for(name,b"".join(chunks)),"cksum mismatch")
    require(p[88:224]==(continuous/"state").read_bytes() and p[159]==1,"ccm mismatch")
    print("pass: six non-overlapping guests, five transfers, ccm 136/136, result",repr(result))


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root/"program").write_bytes(PROGRAM)
        subprocess.run(["sh","vm/build.sh",root,"stock"],check=True)
        run(root)
