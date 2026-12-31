"""Record two isolated VMs and the complete IPv4 trace of their serial link."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import select
import socket
import struct
import subprocess
import tempfile
import time

from host.run import Observer
from relay.verify import check
from witness.launch import start

ROUNDS = 101
LOSSES = {"s": (1, 25, 50, 75, 100), "c": (18, 52, 88)}


def decode(frame):
    return frame.replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")


def parts(packet):
    # Only unfragmented TCP between the two fixture addresses.
    ip = (packet[0] & 15) * 4
    check(len(packet) >= ip+20 and packet[9] == 6, "expected TCP on private link")
    offset = ip + (packet[ip+12] >> 4) * 4
    seq, ack = struct.unpack_from(">II", packet, ip+4)
    return packet[ip+13], seq, ack, packet[offset:]


class Link:
    """Delay or drop whole frames. Never synthesize, terminate or rewrite TCP."""
    def __init__(self, channels, gated, losses):
        self.channels = channels
        self.buffers = {"c": b"", "s": b""}
        self.trace, self.delayed = [], []
        self.gated = gated
        self.produced = self.released = 0
        self.lose = {k: set(v) if losses else set() for k, v in LOSSES.items()}
        self.first = None

    def receive(self, side, us):
        buf = self.channels[side].recv(8192)
        check(buf, "serial peer disconnected")
        frames = (self.buffers[side]+buf).split(b"\xc0")
        self.buffers[side] = frames.pop()
        check(len(self.buffers[side]) <= 1152, "oversized serial frame")
        for frame in frames:
            if not frame:
                continue
            packet = decode(frame)
            flags, seq, ack, payload = parts(packet)
            if flags & 2 and side == "c":
                self.first = (seq+1) & 0xffffffff
            n = None
            if side == "s" and payload:
                n = int(payload[:3])
                self.produced = max(self.produced,n)
            elif side == "c" and payload:
                relative = (seq-self.first) & 0xffffffff
                if relative >= 39 and (relative-39) % 32 == 0:
                    n = 2+(relative-39)//32
            data = b"\xc0"+frame+b"\xc0"
            if n in self.lose[side]:
                self.lose[side].remove(n)
                action = "drop"
            elif self.gated and side == "c" and self.released < self.produced < ROUNDS:
                self.delayed.append(data)
                action = "hold"
            else:
                self.channels["s" if side == "c" else "c"].sendall(data)
                action = "pass"
            self.trace.append([us,side,action,packet.hex()])

    def release(self):
        self.released += 1
        for data in self.delayed:
            self.channels["s"].sendall(data)
        self.delayed.clear()


def sample(qmp, root, g, name):
    # At this point init is not loaded yet. The gate holds off ACKs until
    # the observer has independently seen the replacement and erased slot.
    regs = qmp.query("human-monitor-command", **{"command-line":"info registers"})
    fields = {k:int(v,16) for k,v in re.findall(r"\b(EIP|RIP|CR0|CR3|CPL)=([0-9a-fA-F]+)",regs)}
    pc = fields.get("EIP", fields.get("RIP",0))
    base = (2 if name == "alpha" else 4)<<20
    check(base<=pc<base+65536 and fields["CPL"] == 0, regs)
    check((fields["CR0"]>>31) == int(name=="beta"), "paging")
    identity = []
    for idx,address in enumerate((base, (6<<20)-base)):
        path = root/"sample"
        qmp.query("pmemsave",val=address,size=131072,filename=str(path))
        data = path.read_bytes()
        path.unlink()
        if idx:
            check(data == bytes(131072), "retired slot")
            identity.append(sha256(data).hexdigest())
        else:
            image = (root/(name+".bin")).read_bytes()
            check(len(data)==131072 and data.startswith(image), "active slot")
            identity.append(sha256(data[:len(image)].ljust(65536,b"\x00")).hexdigest())
    return [g,name,pc,fields["CPL"],fields["CR0"],fields["CR3"],*identity]


def observe(root, gated=True, losses=True, inspect=None, *, progress=None):
    with ExitStack() as stack:
        def pair():
            a,b = socket.socketpair()
            return stack.enter_context(a),stack.enter_context(b)
        client,client_side = pair()
        server,server_side = pair()
        mon,ctl = pair()
        link = Link({"c":client_side,"s":server_side},gated,losses)
        peer = start(stack,root,client,"client",[
            "-m","192","-kernel",os.environ["KERNEL"],"-initrd",str(root/"witness-initrd"),
            "-append","console=ttyS0 quiet panic=-1 random.trust_cpu=on","-no-reboot"])
        end = time.monotonic()+180
        while "witness-ready" not in (root/"client").read_text(errors="replace"):
            check(time.monotonic() < end and peer.poll() is None, "Linux startup")
            time.sleep(.05)
        start_ns = time.monotonic_ns()
        def now():
            return (time.monotonic_ns()-start_ns)//1000
        host = start(stack,root,server,"server",[
            "-m","32","-no-reboot","-kernel",str(root/"host.elf")],ctl)
        ctl.close()
        qmp = Observer(mon,stack)
        cursor = n = 0
        samples = []
        current = None
        while now() < 720_000_000:
            readable = select.select([client_side,server_side],[],[],.005)[0]
            for side,sock in link.channels.items():
                if sock in readable:
                    link.receive(side,now())
            log = (root/"server").read_text(errors="replace")
            peerlog = (root/"client").read_text(errors="replace")
            check(host.poll() is None and peer.poll() is None and "fail " not in log
                  and "witness-error" not in peerlog, (log[-500:],peerlog[-300:]))
            lines = log.split("\n")[:-1]
            for line in lines[cursor:]:
                if line.startswith("kernel "):
                    current = line.split()[1]
                if line=="host-ready" or line.startswith("retired "):
                    n += 1
                    if gated or n==1:
                        samples.append([now(),*sample(qmp,root,n,current),now()])
                    if inspect:
                        inspect(qmp,root,n,current)
                    if n == 1:
                        peer.stdin.write(b"start flight\n")
                        peer.stdin.close()
                    else:
                        link.release()
                    if progress and (gated or n==1):
                        progress(samples[-1], lines)
                    elif not progress and n%10 == 1:
                        print(f"{now()/1e6:8.3f} generation {n} {current}",flush=True)
            cursor = len(lines)
            if "host-complete\n" in log and "witness-pass 101\n" in peerlog:
                if not gated:
                    samples.append([now(),*sample(qmp,root,n,current),now()])
                if inspect:
                    inspect(qmp,root,0,current)
                status = qmp.query("query-status")
                check(status["running"] and not set(qmp.events)&{"STOP","RESET","SHUTDOWN"},qmp.events)
                check(n==ROUNDS and not link.delayed and not any(link.lose.values()),"incomplete trial")
                return {"gated":gated,"losses":losses,"samples":samples,
                        "packets":link.trace,"duration_us":now(),"qmp_events":qmp.events,
                        "status":status["status"],"roots":[sha256((root/(k+".root")).read_bytes()).hexdigest()
                                                         for k in ("alpha","beta")],
                        "images":[sha256((root/(k+".bin")).read_bytes().ljust(65536,b"\x00")).hexdigest()
                                  for k in ("alpha","beta")]}
        raise TimeoutError("flight trial")


def save(root,obs,path):
    path.mkdir(parents=True,exist_ok=False)
    for name,src in (("host","server"),("peer","client")):
        (path/(name+".log")).write_text((root/src).read_text(errors="replace"))
    (path/"observer.json").write_text(json.dumps(obs,separators=(",",":"))+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save",type=Path)
    parser.add_argument("--ungated",action="store_true")
    parser.add_argument("--no-loss",action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        subprocess.run(["sh","host/build.sh",root],env=dict(os.environ,FLIGHT="1",HOLD="0"),check=True)
        obs = observe(root,not args.ungated,not args.no_loss)
        dest = args.save or root/"results"
        save(root,obs,dest)
        from .verify import replay
        print(replay(dest))
