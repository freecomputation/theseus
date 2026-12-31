"""Cold handoff. QEMU has no command channel for the system under test."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

import trial
from handoff import require
from cross import SYSTEMS
from swap import Snapshots, Lines


def seed(root, first):
    disk = root/"disk"
    with disk.open("xb") as f:
        f.truncate(8<<20)
    data = os.urandom(6*32768)
    (root/"seed").write_bytes(data)
    meta = bytearray(4096)
    meta[:8] = b"STOCKCK1"
    meta[8:40] = sha256(bytes(524288)).digest()
    meta[352:384] = trial.stock.PINS["cksum"]
    for g in range(6):
        chunk = data[g*32768:(g+1)*32768]
        struct.pack_into(">I",meta,128+4*g,len(chunk))
        meta[160+32*g:192+32*g] = sha256(chunk).digest()
        trial.write(disk,trial.slot(g)+(800<<10),chunk)
    initial = trial.session(root,"initial")
    p = trial.checkpoint(0,bytes(32),meta,(initial/"state").read_bytes(),first)
    trial.write(disk,trial.slot(0),p+p+meta)
    env = (f"# GRUB Environment Block\nowner={SYSTEMS[first]}\ngeneration=0\n"
           f"head={sha256(p).hexdigest()}\nreceipt={'0'*64}\n")
    trial.write(disk,512,env.encode().ljust(1024,b"#"))


def start(stack, root, endpoint, name, args, control=None):
    fd = endpoint.fileno()
    base = [os.environ.get("QEMU","qemu-system-x86_64"),"-accel","tcg","-cpu","max",
            "-display","none","-nic","none","-monitor","none",
            "-serial","stdio","-chardev",f"socket,id=line,fd={fd}","-serial","chardev:line"]
    log = stack.enter_context((root/name).open("wb"))
    fds = [fd]
    if control is not None:
        fds.append(control.fileno())
        base += ["-chardev",f"socket,id=qmp,fd={fds[-1]}","-mon","chardev=qmp,mode=control"]
    child = subprocess.Popen(base+args,pass_fds=fds,stdout=log,stderr=subprocess.STDOUT,
                             stdin=subprocess.PIPE if control is not None or name=="client" else subprocess.DEVNULL)
    endpoint.close()
    stack.callback(child.wait)
    stack.callback(child.kill)
    print(name,"qemu pid",child.pid)
    return child


class Warm(Snapshots):
    def __init__(self, sock, proc, root):
        self.sock = sock
        self.proc = proc
        self.root = root
        self.monitor = Lines(sock.fileno())
        self.resets = []
        require("QMP" in self.monitor.read(time.monotonic()+15),"qmp greeting")
        self.qmp("qmp_capabilities")
        self.node, = [b["inserted"]["node-name"] for b in self.qmp("query-block")
                      if b["device"]=="stick"]
        for name in SYSTEMS:
            if name=="netbsd":
                self.qmp("system_reset")
            self.wait(b"csm-select",1+SYSTEMS.index(name))
            self.send(name[0]+"\r")
            self.wait(b"csm-standby "+name.encode(),1)
            self.snapshot("save",name)
            print("staged",name)
        self.resets.clear()

    def wait(self, marker, count):
        end = time.monotonic()+210
        while time.monotonic()<end:
            buf = (self.root/"server").read_bytes()
            if buf.count(marker)==count:
                return
            if self.proc.poll() is not None or b"relay-error" in buf:
                break
            time.sleep(.1)
        raise RuntimeError((marker,buf[-800:]))

    def send(self, text):
        self.proc.stdin.write(text.encode())
        self.proc.stdin.flush()

    def restore(self,name):
        disk = self.root/"disk"
        before = disk.read_bytes()
        begin = time.monotonic()
        self.snapshot("load",name)
        require(self.qmp("query-status")["running"] and not self.resets,"unexpected reset")
        require(before==disk.read_bytes(),"journal changed during restore")
        self.send("activate\n")
        print("loaded",name,"in",round(time.monotonic()-begin,3),"seconds, disk unchanged")


def machines(root,first,warm=False):
    with ExitStack() as stack:
        a,b = socket.socketpair()
        stack.enter_context(a)
        stack.enter_context(b)
        control = None
        if warm:
            monitor,control = socket.socketpair()
            stack.enter_context(monitor)
            stack.enter_context(control)
        server = start(stack,root,a,"server",[
            "-smp","1","-m","512","-cdrom",str(root/"boot.iso"),"-boot","d",
            "-device","usb-ehci,id=ehci",
            "-drive",f"file={root}/root.img,if=none,id=stick,format=raw,snapshot=on",
            "-device","usb-storage,bus=ehci.0,drive=stick",
            "-drive",f"file={root}/disk,if=none,id=data,format=raw",
            "-device","virtio-blk-pci,drive=data,serial=theseus"],control)
        client = start(stack,root,b,"client",[
            "-m","192","-kernel",os.environ["KERNEL"],"-initrd",str(root/"witness-initrd"),
            "-append","console=ttyS0 quiet panic=-1 random.trust_cpu=on","-no-reboot"])
        if warm:
            control.close()
            images = Warm(monitor,server,root)
            images.restore(SYSTEMS[first])
        begin = time.monotonic()
        counts = [0,0]
        sent = False
        while time.monotonic()-begin < 900:
            time.sleep(.2)
            logs = [(root/name).read_text(errors="replace") for name in ("server","client")]
            for i,log in enumerate(logs):
                lines = log.split("\n")[:-1]
                for line in lines[counts[i]:]:
                    if any(k in line for k in ("relay-","witness-","theseus-boot","(GENERIC)","Linux ")):
                        print(f"{time.monotonic()-begin:.2f}",line.strip())
                    if warm and not i and line.startswith("relay-next "):
                        _,g,owner = line.split()
                        if owner!="done":
                            require(owner==SYSTEMS[(first+int(g))%2],"wrong OS")
                            images.restore(owner)
                counts[i] = len(lines)
            if (any(p.poll() is not None for p in (server,client)) or
                any(x in "".join(logs) for x in ("relay-error","witness-error","theseus-error","panic:","Kernel panic"))):
                raise RuntimeError([s[-700:] for s in logs])
            if not sent and "relay-ready 0" in logs[0] and "witness-ready" in logs[1]:
                client.stdin.write(f"start {SYSTEMS[first]}\n".encode())
                client.stdin.close()
                sent = True
            if "relay-next 6 done" in logs[0] and "witness-pass 6" in logs[1]:
                if warm:
                    require(images.qmp("query-status")["running"] and not images.resets,"reset")
                    print("warm run finished with no qmp reset during work")
                return
        raise TimeoutError([s[-800:] for s in logs])


def validate(root,first,warm,dest=None):
    from .evidence import save, transcript, replay
    from .verify import verify
    from .verify_test import verify_faults
    server,client = [(root/n).read_text(errors="replace") for n in ("server","client")]
    args = transcript(server,client,first,warm,raw=(root/"disk").read_bytes())
    verify(root,first,*args)
    verify_faults(root,first,*args)
    if dest:
        save(root,dest,first,warm)
        replay(dest)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--warm",action="store_true")
    parser.add_argument("--first",choices=SYSTEMS,default="linux")
    parser.add_argument("--save",type=Path,help="new private directory for evidence")
    options = parser.parse_args()
    first = SYSTEMS.index(options.first)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root/"program").write_bytes(trial.PROGRAM)
        subprocess.run(["sh","relay/build.sh",root,"warm" if options.warm else "relay"],check=True)
        seed(root,first)
        machines(root,first,options.warm)
        validate(root,first,options.warm,options.save)
