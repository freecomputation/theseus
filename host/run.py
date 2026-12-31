"""Observe a direct i386 kernel handoff in disposable QEMU machines."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time

from witness.launch import start
from .verify import verify, controls
from relay.verify import check

SLOT = 131072


class Observer:
    def __init__(self, sock, stack):
        self.sock = sock
        self.events = []
        self.reader = stack.enter_context(sock.makefile("rb"))
        check("QMP" in self.read(time.monotonic()+15), "qmp greeting")
        self.query("qmp_capabilities")

    def read(self, deadline):
        self.sock.settimeout(max(.01, deadline-time.monotonic()))
        return json.loads(self.reader.readline(65536))

    def query(self, op, **args):
        self.sock.sendall(json.dumps(dict(execute=op,arguments=args)).encode()+b"\n")
        end = time.monotonic()+10
        while True:
            msg = self.read(end)
            if "event" in msg:
                self.events.append(msg["event"])
                continue
            check("return" in msg, msg)
            return msg["return"]

    def sample(self, root, g):
        # No reset, load, stop or resume commands. Observe the current CPU
        # and read only the two disposable physical kernel slots.
        regs = self.query("human-monitor-command", **{"command-line":"info registers"})
        fields = dict(re.findall(r"\b(EIP|RIP|CR0|CR3|CPL)=([0-9a-fA-F]+)",regs))
        pc = int(fields.get("EIP",fields.get("RIP","0")),16)
        cr0,cr3 = [int(fields[k],16) for k in ("CR0","CR3")]
        base = (2 if g%2 else 4)<<20
        check(base<=pc<base+65536 and fields["CPL"]=="0",regs)
        check((cr0>>31)==(g+1)%2 and (cr3==0 if g%2 else base<=cr3<base+65536),regs)
        for retired,address in enumerate((base,(6<<20)-base)):
            path = root/"sample"
            self.query("pmemsave",val=address,size=SLOT,filename=str(path))
            data = path.read_bytes()
            path.unlink()
            if retired:
                check(data==bytes(SLOT),"retired slot is not empty")
            else:
                # Compare the read-only text/rodata portion loaded from the image.
                name = "alpha" if g%2 else "beta"
                image = (root/(name+".bin")).read_bytes()
                init = (root/(name+"-init.bin")).read_bytes()
                page = (root/(name+".root")).read_bytes()
                check(data[65536:69632]==init.ljust(4096,b"\0"),"wrong init text")
                check(len(page)==4096 and image.count(page)==1,"wrong root image")
                check(len(data)==SLOT and data.startswith(image),"kernel bytes changed")
        return f"sample {g} pc={pc:08x} cpl=0 cr0={cr0:08x} cr3={cr3:08x} active=match init=match other=zero"


def observe(root, fault=False):
    records = []
    with ExitStack() as stack:
        a,b = socket.socketpair()
        mon,ctl = socket.socketpair()
        for sock in (a,b,mon,ctl):
            stack.enter_context(sock)
        peer = start(stack,root,b,"client",[
            "-m","192","-kernel",os.environ["KERNEL"],"-initrd",str(root/"witness-initrd"),
            "-append","console=ttyS0 quiet panic=-1 random.trust_cpu=on","-no-reboot"])
        limit = time.monotonic()+120
        while "witness-ready" not in (root/"client").read_text(errors="replace"):
            check(time.monotonic()<limit and peer.poll() is None,"linux witness startup")
            time.sleep(.05)
        begin = time.monotonic_ns()
        def log(source,line):
            usec = (time.monotonic_ns()-begin)//1000
            records.append([usec,source,line])
            print(f"{usec/1e6:8.3f}",source,line,flush=True)
        host = start(stack,root,a,"server",[
            "-m","32","-no-reboot","-kernel",str(root/"host.elf")],ctl)
        ctl.close()
        qmp = Observer(mon, stack)
        offsets = [0,0]
        samples = 0
        while time.monotonic_ns()-begin < 120_000_000_000:
            logs = [(root/p).read_text(errors="replace") for p in ("server","client")]
            for i,text in enumerate(logs):
                lines = text.split("\n")[:-1]
                for line in lines[offsets[i]:]:
                    log(("host","linux")[i],line)
                    if i==0 and line=="host-ready":
                        peer.stdin.write(b"start host\n")
                        peer.stdin.close()
                    if i==0 and line.startswith("ack "):
                        samples+=1
                        log("qmp",qmp.sample(root,samples))
                offsets[i]=len(lines)
            if fault and "fail kernel image\n" in logs[0]:
                check(samples == 1 and "jump " not in logs[0] and
                      "kernel beta" not in logs[0] and "witness-rx 2" not in logs[1],
                      "invalid image passed preflight")
                return records
            check(host.poll() is None and peer.poll() is None and "fail " not in logs[0]
                  and "witness-error" not in logs[1],"guest stopped or reported an error")
            if "host-complete\n" in logs[0] and "witness-pass 6\n" in logs[1]:
                check(not fault, "corrupt kernel accepted")
                status = qmp.query("query-status")
                check(samples==6 and status["running"] and
                      not set(qmp.events).intersection({"STOP","RESET","SHUTDOWN"}),qmp.events)
                log("qmp","status running resets=0 stops=0")
                return records
            time.sleep(.01)
        raise TimeoutError("trial")


def bad_image(root):
    # Flip the first byte of the dormant beta template in a disposable
    # copy. Its expected digest and the observer's originals stay intact.
    path = root/"host.elf"
    data = bytearray(path.read_bytes())
    beta = (root/"beta.bin").read_bytes()
    check(data.count(beta) == 1, "template count")
    data[data.index(beta)] ^= 1
    path.write_bytes(data)
    observe(root, fault=True)
    print("rejected corrupt beta before the first jump")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path, help="new JSON event file")
    parser.add_argument("--fault", action="store_true", help="also boot a corrupted template")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        subprocess.run(["sh","host/build.sh",root],check=True)
        m = (root/"manifest").read_bytes()
        roots = [sha256((root/(name+".root")).read_bytes()).hexdigest() for name in ("alpha","beta")]
        capture = dict(images=[m[:32].hex(),m[32:].hex()], roots=roots, events=observe(root))
        print(verify(capture))
        print(controls(capture))
        if args.fault:
            bad_image(root)
        if args.save:
            with args.save.open("x") as out:
                json.dump(capture,out,indent=2)
                out.write("\n")
