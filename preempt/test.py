"""Test the exact native Linux profile with pipe input and temporary files."""
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import tempfile

fixture = Path(os.environ["BASE"])/"usr/bin/cksum"
pin = dict(line.split()[::-1] for line in Path("stock/fixtures.sha256").read_text().splitlines())
if sha256(fixture.read_bytes()).hexdigest()!=pin["cksum"]:
    raise ValueError("wrong fixture")
targets = [0x602a9f,0x602ac6,0x602b13,0x602b9f,0x602ba8]


def run(frame, data, flags, status):
    with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst, fixture.open("rb") as app:
        src.write(frame)
        src.seek(0)
        fds = src.fileno(), dst.fileno(), app.fileno()
        redirect = " ".join(f"{n}<&{fd}" for n,fd in enumerate(fds,3))
        job = subprocess.run(["sh","-c",'exec build/preempt/linux '+redirect+" x"*flags],
                             input=data, stdout=subprocess.PIPE, pass_fds=fds, timeout=10)
        if job.returncode!=status:
            raise RuntimeError((flags,job.returncode,status))
        dst.seek(0)
        return dst.read(),job.stdout


def check(data):
    result = subprocess.check_output(["cksum"],input=data)
    frame = b""
    for i,pc in enumerate(targets):
        frame,out = run(frame,data[32768*i:32768*(i+1)],int(i!=0),75)
        if len(frame)!=524288 or out or struct.unpack_from("<Q",frame,104)[0]!=pc:
            raise ValueError(("wrong trap",i))
        if struct.unpack_from("<QQQ",frame,72)!=(32768*(i+1),0,i+1):
            raise ValueError("wrong totals")
        print(i+1,hex(pc),"steps",struct.unpack_from("<Q",frame,240)[0])
    empty,out = run(frame,data[32768*5:],3,0)
    if out!=result or empty:
        raise ValueError((out,result))
    print("matched",out.strip())
    # In an isolated local control, bypass journal integrity and invert ZF
    # just before the saved jne. This drops pending work from the checksum.
    wrong_flags = bytearray(frame)
    wrong_flags[112] ^= 0x40
    _,wrong = run(wrong_flags,data[32768*5:],3,0)
    if data==bytes(range(256))*768 and wrong==result:
        raise ValueError("flag control unexpectedly matched")
    if data==bytes(range(256))*768:
        print("flag control changed checksum",wrong.strip())
    for offset in (104,113,247):
        bad = bytearray(frame)
        bad[offset] ^= 128
        run(bad,data[32768*5:],3,101)


for data in (bytes(196608),os.urandom(196608),bytes(range(256))*768):
    check(data)
run(b"",b"truncated",0,98)
print("pass: five instruction traps per stream, invalid pc, flags, step count and short input rejected")
