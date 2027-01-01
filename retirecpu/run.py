"""Launch one diskless PC with two CPU owners. QMP only observes."""
import argparse
import base64
import gzip
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import time

from bridge.run import check, program, source
from host.run import Observer
from . import boot
from .peer import Peer
from .display import row, conclusions


def build(root, initial, native, tcp, reject=False, *, rejoin=False, autonomous=False,
          signal="normal", reclaim=None):
    if reclaim is not None:
        check(autonomous and reclaim in ("clean","dirty") and signal in ("normal","retry"),
              "reclamation requires autonomous handoff")
        (root/"reclaim").write_text(reclaim)
    check(signal == "normal" or (autonomous and signal in ("omit","wrong-digest","retry")), "signal mode")
    if autonomous:
        check(rejoin, "expected application processor layout")
        (root/"autonomous").write_text(signal)
    if rejoin:
        check(not reject, "incompatible trial modes")
        (root/"rejoin").touch()
    nonce = os.urandom(16)
    (root/"program").write_bytes(program(initial))
    (root/"nonce").write_bytes(nonce)
    if reject:
        check(not native and not tcp,"rejection uses CCM only")
        (root/"reject").touch()
    if native:
        data=source(nonce)
        (root/"chunk").write_bytes(data[:32768])
        (root/"tail").write_bytes(data[32768:])
    if tcp:
        (root/"tcp").touch()
    subprocess.run(["sh","retirecpu/guest.sh",root],check=True)
    subprocess.run(["sh","retirecpu/core/build.sh",root],check=True)
    boot.prepare(root,Path(os.environ["KERNEL"]),rejoin=rejoin)


def registers(qmp):
    text = qmp.query("human-monitor-command",**{"command-line":"info registers -a"})
    parts = re.split(r"CPU#(\d+)\s*",text)
    check(parts[1::2]==["0","1"], "processor ordering")
    rows = parts[2::2]
    check(len(rows)==2, "two CPU samples expected: "+text[:180])
    return [{k:int(v,16) for k,v in re.findall(r"\b(RIP|EIP|RFL|EFL|CPL|HLT|CR0|CR3)=([0-9a-fA-F]+)",row)}
            for row in rows]


def run(root, initial, *, deny=None):
    linux, core = root/"linux.log", root/"core.log"
    reclaim = (root/"reclaim").exists()
    if reclaim:
        check((root/"reclaim").read_text()=="clean" and (root/"tcp").exists()
              and (root/"chunk").exists(), "expected native and tcp for memory observation")
    with ExitStack() as stack:
        peer = Peer(stack,root) if (root/"tcp").exists() else None
        mon,ctl = socket.socketpair()
        for s in (mon,ctl):
            stack.enter_context(s)
        fds = [ctl.fileno()]
        cmd = [os.environ.get("QEMU","qemu-system-x86_64"),*boot.machine(root),
               "-chardev",f"socket,id=qmp,fd={ctl.fileno()}","-mon","chardev=qmp,mode=control"]
        endpoints = ()
        if (root/"autonomous").exists():
            from autonomous.wiring import console
            endpoints = console(root,stack,cmd,fds)
        else:
            cmd += ["-serial",f"file:{linux}"]
        if peer:
            fds.append(peer.fd)
            cmd += ["-chardev",f"socket,id=wire,fd={peer.fd}","-serial","chardev:wire"]
        else:
            cmd += ["-serial","null"]
        cmd += ["-debugcon",f"file:{core}"]
        watch = None
        if (root/"rejoin").exists():
            from rejoin.watch import Monitor, mapping
            if endpoints:
                if reclaim:
                    from reclaim.watch import Observer as Passive
                else:
                    from autonomous.watch import Observer as Passive
                check(not deny,"autonomous trials have no external grants")
                watch = Passive(root)
            else:
                watch = Monitor(root,initial,stack,fds,cmd,deny)
        if deny:
            check(watch and not peer and not (root/"chunk").exists(), "deny uses ccm rejoin")
        lid = 1 if watch else 0
        vm = subprocess.Popen(cmd,stdin=subprocess.DEVNULL,pass_fds=fds)
        print("server qemu pid",vm.pid,flush=True)
        stack.callback(vm.wait)
        stack.callback(vm.kill)
        ctl.close()
        for endpoint in endpoints:
            endpoint.close()
        if endpoints:
            print("server   console linked inside vm   no host grants",flush=True)
        qmp = Observer(mon,stack)
        if watch:
            watch.maps.append(mapping(qmp))
        start = time.monotonic_ns()

        def read(addr,n):
            tmp=root/"physical"
            qmp.query("pmemsave",val=addr,size=n,filename=str(tmp))
            buf=tmp.read_bytes()
            tmp.unlink()
            check(len(buf)==n, "short read")
            return buf

        def us():
            return (time.monotonic_ns()-start)//1000

        timeline, samples = [], {}
        cursor = {"linux":0, "theseus":0}
        bar = None
        ready = done = False
        while us() < 210_000_000:
            for owner,path in (("linux",linux),("theseus",core)):
                if not path.exists():
                    continue
                lines=path.read_text(errors="replace").split("\n")[:-1]
                for line in lines[cursor[owner]:]:
                    if owner=="linux" and "Linux version " in line and "running" not in samples:
                        samples["running"]=[us(),registers(qmp)]
                        print(f"{us()/1e6:7.3f}  qmp      linux and theseus both executing",flush=True)
                    if "panic" in line.lower() and "panic=" not in line:
                        raise RuntimeError("\n".join(lines[-15:]))
                    if endpoints and (line.startswith("autonomous-") or (reclaim and line.startswith("reclaim-"))):
                        watch.event(us(),owner,line)
                    if watch and not endpoints and owner=="theseus" and line.startswith("rejoin-"):
                        watch.event(us(),line)
                    if line.startswith("retirecpu-") or "System halted" in line:
                        now=us()
                        if not watch or line not in watch.quiet:
                            print(row(now, owner, line, linux=lid),flush=True)
                        timeline.append([now, owner, line])
                        if line.startswith("retirecpu-ready "):
                            bar = int(line.split()[-1])
                        if line.startswith("retirecpu-adopt "):
                            check("parked" in samples, "adoption before witnessed Linux halt")
                        if line=="retirecpu-tcp ready":
                            peer.begin()
                        if line=="retirecpu-halt linux":
                            ready=True
                        if line.startswith("retirecpu-pass") or line.startswith("retirecpu-fail"):
                            done=True
                cursor[owner]=len(lines)
            if ready and "parked" not in samples:
                cpus=registers(qmp)
                if cpus[lid]["HLT"]==1 and cpus[lid]["CPL"]==0 and not (cpus[lid]["RFL"]&512):
                    samples["parked"]=[us(),cpus]
                    print(f"{us()/1e6:7.3f}  qmp      cpu {lid}  hlt=1  if=0  rip={cpus[lid]['RIP']:#x}",flush=True)
                    check(cpus[1-lid]["HLT"]==0, "receiver already stopped")
                    frozen=read(bar,512)
                    check(b"retirecpu-adopt" not in core.read_bytes(), "missed halt window")
                    samples["handoff"]=[us(),frozen.hex()]
            if watch:
                watch.poll(samples,qmp,registers,read,us)
            if done:
                break
            check(vm.poll() is None, "VM exited")
            time.sleep(.015)
        else:
            raise TimeoutError((registers(qmp),linux.read_text()[-500:]))
        if deny:
            check(timeline[-1][2]=="retirecpu-fail grant", "expected refusal")
        elif not (root/"reject").exists():
            check(timeline[-1][2].startswith("retirecpu-pass"),timeline[-1][2])
        peer_data = peer.finish() if peer else None
        time.sleep(.15)
        samples["finished"]=[us(),registers(qmp)]
        if watch:
            extra = watch.finish(samples,qmp,read,peer,start)
            if not deny:
                print(f"{us()/1e6:7.3f}  qmp      both processors parked in theseus",flush=True)
        else:
            check(samples["parked"][1][0]==samples["finished"][1][0], "Linux CPU changed after halt")
            print(f"{us()/1e6:7.3f}  qmp      cpu 0  hlt=1  if=0  rip unchanged", flush=True)
        check(bar is not None, "unknown BAR")
        header=read(bar,512)
        image=(root/"core.bin").read_bytes()
        check(read(boot.CORE,len(image))==image,"receiver image mismatch")
        frame = b""
        if (root/"chunk").exists():
            frame = read(boot.CORE+0x40000,512<<10)
            check(sha256(frame).digest()==header[173:205] and
                  frame==read(bar+4096,512<<10), "frame copy")
        status = qmp.query("query-status")
        record=dict(initial=initial,nonce=(root/"nonce").read_bytes().hex(), header=header.hex(),
                    reject=(root/"reject").exists(),native=bool(frame),tcp=bool(peer),
                    frame=base64.b64encode(gzip.compress(frame,mtime=0)).decode() if frame else "",
                    samples=samples,timeline=timeline,qmp_events=qmp.events,status=status["status"],
                    images={p:sha256((root/p).read_bytes()).hexdigest() for p in
                            ("core.bin","boot.elf","params","linux.bin","initrd")})
        if watch:
            record["autonomous" if endpoints else "rejoin"] = extra
        if reclaim:
            final = registers(qmp)
            check(final==samples["finished"][1], "processors moved during memory scan")
            watch.ram["scanned"] = [us(),final]
            record["reclaim"] = watch.ram
            if (root/"slot").exists():
                record["vote"] = dict(fault=int((root/"slot").read_text()),
                    before=read(boot.CORE+0xf6000,1536).hex(),
                    after=[read(boot.CORE+x,512).hex() for x in (0xf1000,0xf4000,0xf5000)])
        if frame:
            arena = 0x400000 if reclaim else boot.CORE+0x100000
            counters=struct.unpack("<5I",read(boot.CORE+0xc0000+28,20))
            check(8<=counters[2]<=17, "native output size")
            record["resume"] = dict(counters=list(counters),
                stdout=read(boot.CORE+0xc0000+64,counters[2]).decode("ascii"),
                active=list(struct.unpack("<3Q",read(arena+72,24))),
                tail=sha256(read(boot.CORE+0x1f0000,32768)).hexdigest())
        if peer:
            record["peer"]=peer_data
        return record


if __name__ == "__main__":
    from .verify import verify, controls
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--initial", type=int, default=1000)
    p.add_argument("--native", action="store_true", help="resume the amd64 cksum program")
    p.add_argument("--tcp", action="store_true", help="include an isolated Linux peer")
    p.add_argument("--reject", action="store_true", help="damage the sealed CCM state")
    p.add_argument("-o", "--save", type=Path, help="new capture path")
    args = p.parse_args()
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        check(not args.save.exists(), "choose a new result path")
    print("building linux initramfs and theseus receiver", flush=True)
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        build(root, args.initial, args.native, args.tcp, args.reject)
        data = run(root, args.initial)
    verify(data)
    for line in conclusions(data):
        print(line, flush=True)
    count = controls(data)
    print(f"verify   {count} altered captures rejected")
    if args.save:
        with args.save.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
