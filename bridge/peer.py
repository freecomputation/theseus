"""Isolated Linux client and passive serial packet capture for bridge trials."""
import os
from pathlib import Path
import select
import socket
import subprocess
import threading
import time

from flight.run import decode
from witness.launch import start
from .wire_verify import ROLES


class Peer:
    """An independently booted Linux guest. The relay only copies UART bytes."""

    def __init__(self, stack, root, *, mode="bridge"):
        self.mode = mode
        self.rounds = len(ROLES[mode])
        self.root = Path(root)/"tcp-client"
        self.root.mkdir()
        subprocess.run(["sh","witness/build.sh",self.root], check=True)

        def pair():
            a,b = socket.socketpair()
            return stack.enter_context(a),stack.enter_context(b)

        client,client_side = pair()
        server,server_side = pair()
        self.fd = server.fileno()
        self.sides = {"c":client_side,"s":server_side}
        self.packets = []
        self.stop = threading.Event()
        self.error = None
        self.proc = start(stack,self.root,client,"client",[
            "-m","192","-kernel",os.environ["KERNEL"],"-initrd",str(self.root/"witness-initrd"),
            "-append","console=ttyS0 quiet panic=-1 random.trust_cpu=on","-no-reboot"])
        self.thread = threading.Thread(target=self.transfer, daemon=True)
        self.wait("witness-ready",180)
        stack.callback(self.close)

    def transfer(self):
        residual = {"c":b"","s":b""}
        try:
            while not self.stop.is_set():
                readable = select.select(list(self.sides.values()),[],[],.05)[0]
                for source,channel in self.sides.items():
                    if channel not in readable:
                        continue
                    data = channel.recv(8192)
                    if not data:
                        raise EOFError("serial peer closed")
                    us = (time.monotonic_ns()-self.begin_ns)//1000
                    frames = (residual[source]+data).split(b"\xc0")
                    residual[source] = frames.pop()
                    if len(residual[source])>1152:
                        raise ValueError("oversized serial frame")
                    for frame in frames:
                        if frame:
                            self.packets.append([us,source,"pass",decode(frame).hex()])
                    self.sides["s" if source=="c" else "c"].sendall(data)
        except Exception as exc:
            self.error = exc

    def wait(self,marker,timeout):
        limit = time.monotonic()+timeout
        while True:
            if self.error:
                raise self.error
            log = (self.root/"client").read_text(errors="replace")
            if self.proc.poll() is not None or "witness-error" in log or time.monotonic()>limit:
                raise RuntimeError(f"waiting for {marker}: {log[-700:]}")
            if marker+"\n" in log:
                return log.splitlines()
            time.sleep(.05)

    def begin(self):
        self.begin_ns = time.monotonic_ns()
        self.thread.start()
        self.proc.stdin.write(f"start {self.mode}\n".encode())
        self.proc.stdin.close()

    def close(self):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join(2)
            if self.thread.is_alive():
                raise TimeoutError("serial link shutdown")

    def finish(self):
        lines = self.wait(f"witness-pass {self.rounds}",90)
        self.close()
        if self.error:
            raise self.error
        if "witness-wire syn=1 synack=1 rst=0 fin=0" not in lines:
            raise ValueError("expected exactly one intact connection")
        return {"client":lines,"packets":self.packets}
