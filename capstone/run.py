"""Observe the same native program, queued TCP and control handoffs together."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib

from flight.run import observe, save
from native.fixture import source
from native.reference import run as linux
from relay.verify import check


class Inspector:
    def __init__(self, expected, payload):
        self.payload = payload
        self.prefixes = []
        self.expected = expected
        self.frames = []
        self.output = None

    def __call__(self, qmp, root, n, name):
        def read(address, length):
            dest = root/"physical"
            qmp.query("pmemsave",val=address,size=length,filename=str(dest))
            data = dest.read_bytes()
            dest.unlink()
            check(len(data)==length, "physical length")
            return data

        base = (2 if name=="alpha" else 4)<<20
        if not n:
            stream = read(0xa00000,len(self.expected))
            check(stream==self.expected and zlib.decompress(stream)==source(), "native output")
            self.output = sha256(stream).hexdigest()
            return
        # At host-ready or retirement, the peer's next bytes have not yet
        # been released. The state belongs to this slot and remains frozen.
        check(read(0x100000,65536)==bytes(65536), "resident loader")
        owner = base+0x15000
        state = read(owner,460)
        check(struct.unpack_from("<I",state)[0]==n-1, "wrong ownership epoch")
        if n==1:
            frame = struct.pack("<13I",*([0]*9+[27,2,16384,35]))
            check(state==bytes(4)+2*frame+bytes(352), "initial state")
        else:
            frozen = read(base+0x19800,460)
            check(frozen[368:428]==state[368:428], "native registers differ")
            state = frozen
            check(sha256(state[:-32]).digest()==state[-32:], "control block digest")
            # 13 saved register words, then two syscall offsets.
            regs = struct.unpack_from("<15I",state,368)
            check(regs[9]==27 and regs[12]==35 and regs[10]&512, "privilege")
            if self.payload:
                length = regs[14]
                check(16384 <= length < len(self.expected), "no partial stream")
                prefix = read(0xa00000, length)
                check(prefix == self.expected[:length], "in-progress stream")
                self.prefixes.append(sha256(prefix).hexdigest())
            self.frames.append([n-1,owner,state.hex()])


def build(root, payload=False, *, quiet=False):
    env = dict(os.environ, FLIGHT="1", EXPERIMENT="1", NATIVE="1", INJECT="1", HOLD="0",
               STANDALONE="0", PAYLOAD=str(int(payload)))
    subprocess.run(["sh","host/build.sh",root], env=env, check=True, capture_output=quiet)


def record(root, path, expected, payload=False, *, progress=None):
    inspector = Inspector(expected, payload)
    def report(sample, lines):
        progress(sample, lines, inspector.frames)
    observation = observe(root, inspect=inspector, progress=report if progress else None)
    check(len(inspector.frames)==100 and inspector.output,"incomplete observation")
    save(root,observation,path)
    record = dict(elf=sha256((root/"zpipe.elf").read_bytes()).hexdigest(),
                  input=sha256(source()).hexdigest(),output=inspector.output,
                  compared_bytes=len(expected),frames=inspector.frames)
    if payload:
        record["prefixes"] = inspector.prefixes
    (path/"native.json").write_text(json.dumps(record,separators=(",",":"))+"\n")


def trial(root, path, payload=False):
    build(root, payload)
    with tempfile.TemporaryDirectory() as tmp:
        expected = linux(root,Path(tmp))
    record(root, path, expected, payload)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save",type=Path,required=True)
    parser.add_argument("--payload",action="store_true",help="begin timer stops after 16 KiB of output")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        trial(Path(tmp).resolve(),args.save,args.payload)
    from .verify import replay
    replay(args.save,json.loads((args.save/"native.json").read_text())["elf"],args.payload)
