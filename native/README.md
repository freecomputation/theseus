# one static linux i386 executable

[linux 6.12.107](linux.log) · [linux 6.12.117](linux-117.log) ·
[guest loader and syscall profile](native.h)

the native workload is mark adler's zpipe and zlib 1.3.1, built once
from the [pinned source files](../runtime/sources.sha256). the build
uses a small static linux startup routine and a subset of libc supplied
here. the upstream sources are unchanged. the resulting 32-bit linux
elf has no calls into theseus and contains no migration instructions.
it is a source-built application, not a preinstalled system binary.

the same 47,608-byte elf compressed 131,072 deterministic input bytes
to 131,118 bytes in both stock linux guests. the input is synthetic and
intentionally incompressible. each guest ran the same binary with
`-d` to restore the input and compared every byte. the runner retrieved
the complete compressed stream and checked it against independent
compression and decompression using python's zlib (1.4 in these runs).

## run the reference

from the repository root, use the [host setup](../host/README.md) with
a linux kernel supporting ia32 emulation and busybox with base64, cmp,
sha256sum and cpio. set `ZLIB` to an extracted zlib 1.3.1 source tree.

```sh
python3 -m native.reference --check
python3 -m native.reference
```

the first command verifies the recorded logs and rejects seven altered
copies of each. the second builds the elf and launches a diskless linux
vm. to test the exact artifact from a local host build, use
`python3 -m native.reference --build /path/to/build` with a trusted
directory containing `zpipe.elf` and `native.input`. compiler changes
can change the elf digest. compare the two native markers from the
same build when checking a fresh trial. the saved logs pin gcc 14.2.0
and binutils 2.44.

## execution boundary

the loader maps the original elf load segments into a 1 mib region
starting at physical address 0x900000. the executable sees the same
addresses under either kernel. a minimal initial stack supplies argc
and argv. only linux i386 read from stdin, write to stdout and a
successful exit are accepted. the profile bounds each user pointer,
tracks both file offsets, and checks the final output size and sha256.

only trusted locally built images belong in this test. the loader
expects one fixed layout. it has no dynamic linker, general linux
compatibility layer or protection against hostile code. the static
allocator serves one zpipe invocation per process. successful execution
of this fixture does not establish migration of arbitrary executables.
