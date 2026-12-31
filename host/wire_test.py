"""Host-only checks using mock UART bytes. No network or VM required."""
import ctypes
import hashlib
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
cc = ["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror"]
with tempfile.TemporaryDirectory() as tmp:
    exe, lib = Path(tmp)/"test", Path(tmp)/"digest.so"
    subprocess.run(cc + ["wire_test.c", "-o", exe], cwd=here, check=True)
    subprocess.run([exe], check=True, timeout=10)
    subprocess.run(cc + ["-fPIC", "-shared", "digest.c", "-o", lib], cwd=here, check=True)
    digest = ctypes.CDLL(str(lib)).digest
    digest.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)
    digest.restype = None
    out = ctypes.create_string_buffer(32)
    data = bytes(range(256))*4096
    vectors = [b"abc", b"a"*1000000, data, data[:4096], data[:65536]]
    vectors.extend(data[:n] for n in range(256))
    for src in vectors:
        digest(src, len(src), out)
        if out.raw != hashlib.sha256(src).digest():
            raise RuntimeError(f"sha256 mismatch for length {len(src)}")
    print(f"pass: {len(vectors)} sha256 vectors matched hashlib")
