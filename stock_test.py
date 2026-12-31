"""Exercise the two fixed profiles with private test streams on Linux."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile

import stock_cases as stock


def check(name, chunks):
    path = Path(os.environ["BASE"])/"usr/bin"/name
    if sha256(path.read_bytes()).digest()!=stock.PINS[name]:
        raise ValueError("unexpected fixture")
    expected = stock.expected_for(name,b"".join(chunks))
    frame = b""
    for i,chunk in enumerate(chunks):
        last = i==len(chunks)-1
        with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst, path.open("rb") as app:
            src.write(frame)
            src.seek(0)
            flags = (i>0)+2*last
            fds = src.fileno(),dst.fileno(),app.fileno()
            redirect = " ".join(f"{n}<&{fd}" for n,fd in enumerate(fds,3))
            run = subprocess.run(["sh","-c",'exec "$1" '+redirect+" x"*flags,
                                  "test",Path("build")/name/"linux"],
                                 input=chunk,stdout=subprocess.PIPE,pass_fds=fds,timeout=10)
            dst.seek(0)
            frame = dst.read()
            if run.returncode!=(0 if last else 75) or run.stdout!=(expected if last else b""):
                raise RuntimeError((name,i,run.returncode,run.stdout,expected))
            if not last:
                stock.check_trace(name,frame)


for name in stock.TAGS:
    for chunks in ([b""],[b"abc",b"def",b"\n"],[b"a",b"",b"z"],
                   [b"one\ttwo ",b"three\nfour",b"teen"],
                   stock.data_for(name,[32771,21845,49153,16383,45067,31013])):
        check(name,chunks)
    print(name,"passed 5 local cases")
