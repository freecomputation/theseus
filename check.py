"""Run only locally built test binaries with private, in-memory test data."""
from pathlib import Path
import os
import subprocess
import tempfile
import zlib


def reference(root, data):
    expected = subprocess.check_output([root/"reference"], input=data)
    if zlib.decompress(expected) != data:
        raise RuntimeError("invalid reference")
    return expected


def check(root, chunks):
    data = b"".join(chunks)
    expected = reference(root, data)
    image = b""
    output = bytearray()
    for g, chunk in enumerate(chunks):
        last = g == len(chunks)-1
        with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as dst:
            src.write(image)
            src.seek(0)
            flags = int(g>0)+2*last
            # Assign the private checkpoint files to the runtime ABI.
            cmd = f'exec "$1" 3<&{src.fileno()} 4>&{dst.fileno()}' + " x"*flags
            p = subprocess.run(["sh","-c",cmd,"test",root/"app-linux"],
                               pass_fds=(src.fileno(),dst.fileno()),input=chunk,
                               stdout=subprocess.PIPE,timeout=10)
            dst.seek(0)
            image = dst.read()
            output.extend(p.stdout)
            if p.returncode != (0 if last else 75) or len(image) != (0 if last else 524288):
                raise RuntimeError((g,p.returncode,len(image)))
    if output != expected:
        raise RuntimeError("compressed stream differs")


if __name__=="__main__":
    for data in (b"",b"a",bytes(98304),b"abcde"*32768,os.urandom(214517)):
        for n in (1,16383,16384,16385,32771):
            check(Path("build"),[data[:n],data[n:n+33767],data[n+33767:]])
    print("25 split-stream tests passed")
