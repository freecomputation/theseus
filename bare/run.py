"""Boot a BIOS CD in one disposable PC. QMP only reads machine state."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import zlib

from host.run import Observer
from native.fixture import source
from native.reference import check_filter
from relay.verify import check, portable_states, Mismatch


def digest(data):
    return sha256(data).hexdigest()


def observe(root,cpu="max"):
    with ExitStack() as stack:
        a,b = socket.socketpair()
        for s in a,b:
            stack.enter_context(s)
        fd = b.fileno()
        proc = subprocess.Popen([
            os.environ.get("QEMU","qemu-system-x86_64"),
            "-machine","pc","-accel","tcg","-cpu",cpu,"-smp","1","-m","64",
            "-no-reboot","-nodefaults","-display","none","-device","VGA",
            "-nic","none","-serial","none","-monitor","none","-boot","order=d,strict=on",
            "-drive","id=disc,file=boot.iso,format=raw,if=none,media=cdrom,readonly=on",
            "-device","ide-cd,drive=disc",
            "-chardev",f"socket,id=qmp,fd={fd}","-mon","chardev=qmp,mode=control"],
            stdin=subprocess.DEVNULL,pass_fds=(fd,),cwd=root)
        b.close()
        stack.callback(proc.wait)
        stack.callback(proc.kill)
        qmp = Observer(a,stack)

        def read(addr,n):
            path = root/"sample"
            qmp.query("pmemsave",val=addr,size=n,filename=str(path))
            data = path.read_bytes()
            path.unlink()
            check(len(data)==n, "short physical read")
            return data

        def screen():
            raw = read(0xb8000,4000)[::2].replace(b"\0",b" ").decode("cp437")
            return "".join(raw[i:i+80].rstrip()+"\n" for i in range(0,2000,80))

        media = qmp.query("query-block")
        check(len(media)==1 and media[0]["device"]=="disc" and media[0]["inserted"]["ro"],
              "expected one read-only CD")
        until = time.monotonic()+180
        log = b""
        prefix = None
        expected = zlib.compress(source())
        while time.monotonic()<until:
            status = qmp.query("query-status")
            check(status["running"] and proc.poll() is None,"machine stopped")
            size = int.from_bytes(read(0xb00000,4),"little")
            if 0<size<=0xffffc and size!=len(log):
                log = read(0xb00004,size)
                if b"fail " in log:
                    raise RuntimeError(log[-450:])
                if prefix is None and b"partial-output " in log:
                    m = re.search(rb"partial-output (\d+)\n",log)
                    if m:
                        n = int(m[1])
                        check(16384<=n<len(expected),"invalid partial output length")
                        data = read(0xa00000,n)
                        check(data==expected[:n],"wrong intermediate bytes")
                        # Confirm that the prefix was already present before the
                        # final generation was installed.
                        current = int.from_bytes(read(0xb00000,4),"little")
                        check(current<=0xffffc, "transcript size")
                        accepted = read(0xb00004,current).count(b"\nadopt ")
                        check(1<=accepted<100,"missed intermediate observation")
                        prefix = [n,accepted,digest(data)]
                if log.endswith(b"host-complete\n"):
                    break
            time.sleep(.1)
        else:
            raise TimeoutError((log[-450:],screen()))

        manifest = (root/"manifest").read_bytes()
        actual = read(0xa00000,len(expected))
        check(actual==expected and zlib.decompress(actual)==source(),"native output bytes")
        check(read(0x100000,65536)==bytes(65536),"resident loader")
        sample = qmp.sample(root,101)
        vga = screen()
        final = qmp.query("query-status")
        meta = dict(prefix=prefix,status=final["status"],events=qmp.events,sample=sample,
                    iso=digest((root/"boot.iso").read_bytes()),
                    elf=digest((root/"zpipe.elf").read_bytes()),output=digest(actual),
                    images=[manifest[:32].hex(),manifest[32:].hex()],
                    roots=[digest((root/(n+".root")).read_bytes()) for n in ("alpha","beta")])
        return log.decode("ascii"),vga,meta


def verify(log,vga,meta):
    check(meta["status"]=="running" and not set(meta["events"]) & {"STOP","RESET","SHUTDOWN"},
          "machine restart")
    check(re.fullmatch(r"sample 101 pc=0020[0-9a-f]{4} cpl=0 cr0=000[01]0011 cr3=00000000 "
                       r"active=match init=match other=zero",meta["sample"]),"final kernel")
    output = zlib.compress(source())
    check(meta["output"]==digest(output), "compressed stream")
    check(isinstance(meta.get("prefix"),list) and len(meta["prefix"])==3,"missing intermediate observation")
    size,observed,prefix = meta["prefix"]
    check(16384<=size<len(output) and 1<=observed<100 and prefix==digest(output[:size]),
          "partial output")
    for key in "images","roots":
        check(len(meta[key])==2 and len(set(meta[key]))==2 and
              all(re.fullmatch("[0-9a-f]{64}",v) for v in meta[key]), key)
    rows = vga.splitlines()
    if len(rows)==24:
        rows.append("")  # a blank last row is omitted in the text export
    check(len(rows)==25 and max(map(len,rows))<=80 and
          rows[9].strip()=="progress     complete" and
          rows[11].strip()=="current      100 / 100    kernel     alpha" and
          rows[13].strip()=="result       4003 ccm steps   /   131118 compressed bytes verified"
          and "end of disk-free test" in rows[23],"VGA text")
    check(" ".join(row.strip() for row in rows[16:18]) ==
          '"The operating system is a temporary condition of a computation\'s existence."',
          "VGA quotation")
    lines = log.splitlines()
    start,finish = check_filter(lines,meta["elf"])
    stops = [s for s in lines if s.startswith("trap1 ")]
    check(len(stops)==100,"native preemption count")
    states = portable_states([0]+[40]*100+[3])
    expected = ["loader retired"]
    report,accumulator = bytes(32),0x811c9dc5
    pcs = set()
    for i in range(101):
        generation = i+1
        role = i%2
        name = ("alpha","beta")[role]
        base = (2+2*role)<<20
        target = (6<<20)-base
        image,root = meta["images"][role],meta["roots"][role]
        order = ("01","10")[role]
        expected.extend([f"kernel {name} base {base} sha256 {image}",
                         "host-ready" if not i else f"retired {target} bytes 131072",
                         f"init {name} order {order} root {root}"])
        expected.append(start if not i else stops[i-1].replace("trap1 ","resume "))
        if i==1:
            expected.append(f"partial-output {size}")
        if i<100:
            m = re.fullmatch(rf"trap1 {generation} pc (\d+) sp (\d+)",stops[i])
            check(m and 0x10000<=int(m[1])<0x110000 and
                  0x10000<=int(m[2])<=0x110000,"native registers")
            pcs.add(int(m[1]))
            expected.append(stops[i])
        else:
            expected.append(finish)
        data = report[:16].hex().encode()
        for byte in data:
            accumulator = (accumulator^byte)*16777619&0xffffffff
        state = states[generation]
        report = sha256(b"THOST002"+struct.pack(">I",generation)+report+bytes.fromhex(image)
                        +state+data+struct.pack(">I",accumulator)+bytes.fromhex(root)).digest()
        expected.extend([f"tasks ring3 step {min(generation*40,4003)} stream {accumulator} port 0",
                         "ccm "+state.hex(),f"local {generation} {name} {report.hex()}"])
        if generation<=3:
            vector = (6,32,255)[i]
            expected.extend([f"jump {target}",f"reject {generation} vector {vector}",
                             f"rollback {generation} to {name}"])
        if i<100:
            expected.extend([f"jump {target}",f"adopt {generation} owner {target+0x15000} "
                             f"attempt {int(generation<=3)}"])
    expected.append("host-complete")
    check(len(pcs)>1 and lines==expected,"execution or recovery sequence")
    print(f"verified 100 handoffs, {len(pcs)} distinct pcs, 3 rollbacks, 4003 ccm steps, VGA complete")


def replay(path):
    log = (path/"host.log").read_text()
    vga = (path/"vga.txt").read_text()
    meta = json.loads((path/"trial.json").read_text())
    iso = path/"boot.iso"
    if iso.exists():
        check(digest(iso.read_bytes())==meta["iso"], "ISO hash")
    verify(log,vga,meta)

    def reject(trace=log,screen=vga,details=meta):
        try:
            verify(trace,screen,details)
        except (Mismatch,ValueError):
            return
        raise RuntimeError("accepted altered bare capture")

    for token in ("loader retired","jump ","rollback 2","adopt 3","resume 4",
                  "trap1 95","ccm ","local 101","native-exit"):
        reject(log.replace(token,"missing ",1))
    reject(log.replace("partial-output ","partial-output 1",1))
    reject(screen=vga.replace("progress     complete","progress     failed"))
    reject(details=dict(meta,events=["RESET"]))
    reject(details=dict(meta,output="0"*64))
    reject(details=dict(meta,prefix=[2,1,digest(zlib.compress(source())[:2])]))
    print("rejected 14 altered transcripts and observations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save",type=Path,help="new directory for ISO, transcript and display")
    mode.add_argument("--check",type=Path,help="check saved logs without starting QEMU")
    args = parser.parse_args()
    if args.check:
        replay(args.check)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            subprocess.run(["sh","bare/build.sh",root],check=True)
            log,vga,meta = observe(root)
            print(vga)
            verify(log,vga,meta)
            if args.save:
                path = args.save
                path.mkdir(parents=True,exist_ok=False)
                (path/"host.log").write_text(log)
                (path/"vga.txt").write_text(vga.rstrip()+"\n")
                (path/"trial.json").write_text(json.dumps(meta,indent=2)+"\n")
                shutil.copyfile(root/"boot.iso",path/"boot.iso")
                replay(path)
                print("boot.iso sha256",meta["iso"])
