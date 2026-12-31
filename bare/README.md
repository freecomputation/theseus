# standalone bios cd

this boots the two small x86 systems from one read-only el torito cd.
the initial loader runs once. the workload, image templates, recovery
state, log and outputs reside in ram. the code uses no disk driver,
network adapter, external client or other operating system after boot.

the test runs on a single emulated pc with 64 mib, legacy bios and vga
text. qemu presents one read-only optical device. there is no hard disk
or floppy image. the display reports progress, the active kernel and
the result. the cpu halts at the end with the final display intact.
this is a hardware test candidate. physical execution is unverified.

## reproduce

from the repository root, set `ZLIB` to the extracted zlib 1.3.1
sources as in the [native filter](../native/README.md). use python
3.10+, gcc with freestanding -m32 support, gnu binutils, xorriso, grub
tools, the grub i386-pc module set and qemu-system-x86_64 with tcg.
set `GRUB_DIR` if the modules are outside /usr/lib/grub/i386-pc and
`QEMU` if the emulator is outside PATH.

```sh
python3 -m bare.run --save build/bare
python3 -m bare.run --check build/bare
```

use a new directory for each save. it contains boot.iso, host.log,
vga.txt and trial.json. the second command can also check the text
records alone without the iso. if present the iso hash must match.
to build only the image and intermediate objects, use a different
empty directory with `sh bare/build.sh build/cd`.

## checks

the standalone trial uses x86 debug traps for instruction budgets.
the original program issues ordinary linux i386 read, write and exit
calls through the compatibility profile. the observer matches 100
interrupted pc and stack pairs to their resumes, checks the order of
three injected failures and recoveries, and recomputes all 101 ccm
states and receipts. each stream input derives from the previous
receipt. the separate [flight experiment](../flight/) covers tcp.

after at least 16 kib of compressed output, instruction counting begins.
the monitor compares this prefix against a local compression before
the last handoff. it reads the memory log and final 80 by 25 display. it
checks the final kernel and init images, the cleared loader and
retired runtime slot, and the full compressed output. a vm reset,
shutdown or stop fails the trial. offline verification checks
transcript consistency and rejects 14 altered copies. it cannot
repeat the physical memory observations.

## cpu models

the matrix boots the same recorded bios cd under qemu tcg with one
virtual cpu per run. the three models are `core2duo-v1`,
`SandyBridge-v1` and `max`. each run rebuilds the reference binaries
in a fresh directory, checks the kernel manifest, then boots a copy
of the supplied iso. the iso must match the sha256 in
`bare/results/trial.json`. a fresh cd build can have different
timestamps even with identical kernel binaries.

```sh
python3 -m bare.matrix --iso /path/to/boot.iso --save matrix.json
python3 -m bare.matrix --check bare/results/matrix.json
```

the live run checks each compressed byte and the intermediate prefix
in memory. the saved json includes the qemu version, iso digest,
observations and per-model digests of the transcript, exported vga
text and output. the offline command checks these against the recorded
trial and replays the transcript for each model. this measures cpu
model variation within one emulator. physical machines can differ.

on qemu 10.0.13, tcg warns that the requested sandy bridge
`CPUID.01H:ECX.tsc-deadline` bit is unavailable. the standalone
scheduler uses debug traps and does not depend on this timer.
