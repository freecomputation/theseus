# linux → theseus → netbsd in one virtual machine

this test runs a single chain of kernels on one emulated x86 machine.
linux uses **kexec, a software kernel restart**. the machine stays up
without another firmware pass, a qemu reset, snapshot restore or external
boot selection. the [direct handoff](../host/README.md) is a separate
experiment that avoids kexec between compatible kernels.

## what survives

the same [theseus-ccm](https://github.com/freecomputation/theseus-ccm)
computation executes on all three systems. its 136-byte records include
the program digest, trial identity, step count, program counter, halt
flag, four registers and checksum. a new random identity distinguishes
each trial. the workload sums integers from a selected n down to 1 and
tracks the xor of intermediate sums.

1. the [linux init](main_linux.go) advances the program to step 777.
   it stages the pinned netbsd image, theseus and the running state
   with the linux kexec interface. only the initial linux boot uses
   qemu's kernel loader.
2. the [entry code](core/start.S) leaves long mode. the [freestanding
   theseus kernel](core/kernel.c) installs its own gdt, idt and tss.
   it validates the incoming state, loads the [ring 3 interpreter](../host/tasks.S)
   with the saved registers and pc and dispatches it to step 1554.
   this is a dedicated i386 kernel using the theseus task and interrupt
   code. the alpha/beta root and init pair is absent.
3. theseus writes the new state to a separate 4 mib virtual ide disk
   after checking a fixture marker and the trial identity. it calls
   the netbsd entry point directly, supplying memory, serial console
   and root-device [boot information](https://cdn.netbsd.org/pub/NetBSD/misc/joerg/GENERIC/src/src/sys/arch/x86/include/bootinfo.h.html).
4. netbsd starts normally with a fresh usb-backed root. the [netbsd
   worker](main_netbsd.go) reads the sector, restores the checkpoint,
   verifies the identity and advances the same computation to halt.

## optional native task

the combined run also suspends the unmodified, pinned netbsd amd64
`cksum` utility under the [compatibility profile](../preempt/README.md)
on linux at instruction 0x602a9f in crc_buf. the first 32 kib have
been read. a 16 kib buffer is still pending on the saved stack. linux
places the 512 kib native frame in a separate kexec memory segment.
the i386 kernel checks its sha256, transfers the frame to the virtual
disk and writes the header last. it carries the suspended amd64 frame
without executing the utility. netbsd verifies the digest and restores
the saved pc, stack, flags and registers in a new local process. only
the second half of the input is supplied to that process.

the runner regenerates all 65,536 bytes independently and checks the
result with the host's `cksum`. replay also checks the trapped instruction,
register operands, partial crc and pending bytes against that input.
the published frame is compressed data for inspection. replay never
executes it. use only fresh, locally built images for live trials.

## results

| trial | linux | theseus | netbsd | final sum |
| --- | ---: | ---: | ---: | ---: |
| [6.12.107](results/linux-107.json) | 777 | 1554 | 4003 | 500500 |
| [6.12.107 with cksum](results/native-107.json) | 777 | 1554 | 5351 | 894453 |
| [6.12.117 with cksum](results/native-117.json) | 777 | 1554 | 8199 | 2100225 |

the two 65,536-byte checksum runs returned 3351244627 and 358503172,
respectively. their inputs differ because each run uses a fresh identity.
the four saved runs rejected a total of 65 altered records in replay.

the [fault injection](results/corrupt.json) alters one byte of the ccm
register state after the linux snapshot. theseus rejects it before
dispatch. the harness confirms the entire test disk remains unchanged.
each json capture includes the serial output, image hashes, trial
identity, sector zero and an optional compressed native frame.

the kernel command line uses `noapic nolapic` for linux. an earlier
pilot without those flags reached a protection fault when netbsd first
enabled interrupts. the captured netbsd boots log a missing symbol
table and a failed virtual machine tools probe. neither stopped these
runs. the fixed boot layout targets one qemu pc cpu with 512 mib of
ram. no tcp session, arbitrary process, untrusted image or physical
host upgrade is covered by this chain.

## reproduce

from the repository root, replay the captures with python 3.10 or
later and a posix `cksum` utility.

```sh
python3 -m bridge.verify bridge/results/*.json
```

for fresh runs follow the [sibling repository and vm setup](../docs/run.md)
and [stock fixture setup](../stock/README.md). use gcc with freestanding
-m32 support, gnu binutils, static busybox with cpio, nbmakefs, go 1.23
or later and qemu-system-x86_64 with tcg. no zlib checkout or grub
configuration is needed for this test. export `BASE`, `BUSYBOX`,
`KERNEL`, `MAKEFS` and `NETBSD_KERNEL` as absolute paths. `QEMU` may
override the emulator path. the linux image must support kexec_load
in the guest. use the netbsd 11.1 amd64 generic kernel with sha256
`dab2ca37f505ecb3a4834a7eeab3f7c98c0c02021fdd92193bc8c99d4b370a0e`.
the [stock fixture manifest](../stock/fixtures.sha256) pins the utility.

```sh
python3 -u -m bridge.run --save first.json --reject corrupt.json
python3 -u -m bridge.run --native --initial 2049 --save combined.json
python3 -m bridge.verify first.json corrupt.json combined.json
```

save paths must be new. the first command starts a fresh vm for the
fault injection. the harness creates temporary drives and connects
no physical disk, network or monitor. run only the python harness.
the guest-only startup programs control guest boot and raw guest media.
