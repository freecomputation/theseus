"""Replace a complete guest image in a single QEMU process."""
from contextlib import contextmanager
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time

import trial
from cross import Guest, SYSTEMS
from handoff import require
from vm import Lines


class Snapshots:
    def qmp(self, command, **args):
        self.sock.sendall(json.dumps(dict(execute=command, arguments=args)).encode()+b"\n")
        deadline = time.monotonic()+60
        while True:
            msg = self.monitor.read(deadline)
            if "event" in msg:
                if msg["event"] == "RESET":
                    self.resets.append(msg["data"]["reason"])
                continue
            require("return" in msg, (command,msg))
            return msg["return"]

    def snapshot(self, action, name):
        self.qmp("stop")
        self.qmp("snapshot-"+action, **{"job-id":"switch","tag":name,
                 "vmstate":self.node,"devices":[self.node]})
        end = time.monotonic()+90
        while time.monotonic()<end:
            job, = self.qmp("query-jobs")
            if job["status"]=="concluded":
                self.qmp("job-dismiss",id="switch")
                require("error" not in job,job)
                self.qmp("cont")
                return
            time.sleep(.02)
        raise TimeoutError(action)


class Machine(Guest, Snapshots):
    def __init__(self, root, cores, monitor, peer):
        self.root = root
        self.buffer = b""
        self.log = bytearray()
        self.resets = []
        self.versions = {}
        self.loads = 0
        self.monitor = Lines(monitor.fileno())
        self.name = "firmware"
        self.sock = monitor
        with peer:
            fd = peer.fileno()
            cmd = [os.environ.get("QEMU","qemu-system-x86_64"), "-accel","tcg",
                   "-cpu","max","-smp",str(cores),"-m","512","-display","none",
                   "-nic","none","-monitor","none","-serial","stdio",
                   "-chardev",f"socket,id=qmp,fd={fd}","-mon","chardev=qmp,mode=control",
                   "-cdrom",str(root/"boot.iso"),"-boot","d","-device","usb-ehci,id=ehci",
                   "-drive",f"file={root}/root.img,if=none,id=stick,format=raw,snapshot=on",
                   "-device","usb-storage,bus=ehci.0,drive=stick",
                   "-drive",f"file={root}/disk,if=none,id=data,format=raw",
                   "-device","virtio-blk-pci,drive=data,serial=theseus"]
            self.p = subprocess.Popen(cmd, pass_fds=(fd,), stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def probe(self):
        path = "bin/sh" if self.name=="netbsd" else "bin/busybox"
        nonce = secrets.token_hex(16)
        digest = sha256(nonce.encode()+(self.root/self.name/path).read_bytes()).hexdigest()
        self.send("probe",nonce,f"csm-proof {self.name} {self.versions[self.name]} {digest}")

    def prepare(self):
        require("QMP" in self.monitor.read(time.monotonic()+10),"monitor")
        self.qmp("qmp_capabilities")
        self.node, = [b["inserted"]["node-name"] for b in self.qmp("query-block")
                      if b["device"]=="stick"]
        for name in SYSTEMS:
            if name=="netbsd":
                self.qmp("system_reset")
            self.name = name
            self.expect("csm-select",12)
            self.p.stdin.write(name[0].encode()+b"\r")
            self.p.stdin.flush()
            self.expect("csm-ready "+name,150)
            label = b"Linux" if name=="linux" else b"NetBSD"
            version = re.search(label + rb" ([0-9][^\s]*)",self.log)
            require(version,("missing kernel banner",self.log[:400]))
            self.versions[name] = version[1].decode()
            self.probe()
            self.snapshot("save",name)
            print("saved",name,self.versions[name],"pid",self.p.pid,"setup resets",self.resets)
        self.resets.clear()

    def activate(self,name):
        if self.name!=name:
            disk = self.root/"disk"
            before = disk.read_bytes()
            start = time.monotonic()
            self.snapshot("load",name)
            self.name = name
            self.probe()
            elapsed = time.monotonic()-start
            require(self.qmp("query-status")["running"] and not self.resets,
                    ("unexpected stop or reset",self.resets))
            require(len(before)==8<<20 and before==disk.read_bytes(),"work disk changed")
            self.loads += 1
            print("restored",name,self.versions[name],"pid",self.p.pid,
                  "probe ok",round(elapsed,3),"seconds, disk unchanged")


class Endpoint:
    def __init__(self, machine, name):
        self.machine = machine
        self.name = name

    def send(self,g,digest,expected):
        self.machine.activate(self.name)
        self.machine.send(g,digest,expected)
        if self.machine.exercise_replay and expected=="csm-done 3":
            # Rewind both systems before the normal stale grant test.
            # Neither can remember the commit except through the work disk.
            other, = [name for name in SYSTEMS if name!=self.name]
            self.machine.activate(other)
            self.machine.activate(self.name)
            print("both idle images restored before generation 2 replay")


@contextmanager
def boot(root, cores, exercise_replay=False):
    monitor, peer = socket.socketpair()
    with monitor, peer:
        vm = Machine(root,cores,monitor,peer)
        try:
            vm.exercise_replay = exercise_replay
            vm.prepare()
            yield [Endpoint(vm,name) for name in SYSTEMS]
            require(vm.qmp("query-status")["running"] and not vm.resets,"unexpected reset")
            require(vm.loads>=5,"missing swaps")
            print("pass:",vm.loads,"restores, one qemu pid, zero workload resets")
        finally:
            vm.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stream",action="store_true")
    stream = parser.parse_args().stream
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root/"program").write_bytes(trial.PROGRAM)
        subprocess.run(["sh","vm/build.sh",root,"zpipe" if stream else "stock"],check=True)
        subprocess.run(["sh","vm/iso.sh",root],check=True)
        if stream:
            trial.trial(root,0,None,lambda d,c: boot(d,c,exercise_replay=True))
        else:
            for first, app in enumerate(("wc","cksum")):
                trial.trial(root,first,app,boot)
