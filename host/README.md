# direct kernel replacement on an emulated x86 machine

[recorded events](results.json) · [replay](verify.py) · [rejected image](rejected.log)

one qemu machine boots once. two freestanding i386 builds of the theseus
kernel take turns running its cpu, memory mappings, tasks and tcp endpoint.
a second vm runs an ordinary linux tcp client. the emulator and the
physical operating system underneath it stay in place.

## follow one run

| kernel | base | paging | ccm step | stream accumulator | client port |
| --- | --- | --- | ---: | ---: | ---: |
| alpha | 0x200000 | off | 777 | 1774097104 | 50133 |
| beta | 0x400000 | on | 1554 | 3295473169 | 50133 |
| alpha | 0x200000 | off | 2331 | 29540381 | 50133 |
| beta | 0x400000 | on | 3108 | 951906858 | 50133 |
| alpha | 0x200000 | off | 3885 | 880570735 | 50133 |
| beta | 0x400000 | on | 4003 | 4124193615 | 50133 |

the peer saw one syn, one syn-ack, six reports and no fin or rst through
the final check. each report binds the prior receipt, generation, kernel
digest, 136-byte ccm state, current client challenge and stream result.
the client generates new input after every report. the harness replays the
ccm program and the rolling fnv-1a calculation independently.

## how the handoff works

1. a [multiboot loader](boot.S) installs alpha once. both linked kernel
   images and both task templates are already in ram. the loader has no
   dispatch loop. each [kernel](kernel.c) checks its image, sets up its
   own stack, gdt, idt and tss, and dispatches two [ring 3 tasks](tasks.S).
2. alpha uses segments and runs the ccm interpreter first. beta enables
   paging and write protection, maps the user frames through new linear
   addresses and runs the stream task first. each task returns through
   an interrupt gate. the kernel saves the general registers and the
   hardware return frame. task memory stays at 8 mib and 8 mib + 64 kib.
3. a fixed seven-instruction theseus-ccm program runs in quanta of 777
   steps until halt. the second task keeps an accumulator on its own
   stack across yields. it processes 32 ascii bytes per challenge.
4. the [tcp server](wire.c) waits for the complete application reply
   and drains the serial transmitter. both tasks are suspended. the
   kernel seals the register frames, memory digests, receipt and tcp
   state at 6 mib. no retransmission queue crosses the boundary.
5. the current kernel copies the next template into the other slot,
   checks its digest and jumps directly to its [entry point](entry.S).
   the incoming kernel takes over, validates the handoff, clears the old
   128 kib runtime slot including the old stack, and resumes the tasks.
   pristine templates remain available for later installations.

## independent observations and controls

the [runner](run.py) launches qemu with one virtual cpu, no network card,
no disk and reboot disabled. a private socket links the two emulated
serial ports. the linux peer uses tun and a single connect call.
the machine under test receives no qmp command to switch kernels.

the observer reads registers and physical memory after each acknowledged
report. it checks the ring 0 instruction pointer, paging mode, page
directory, active binary prefix and all 131,072 bytes of the other slot.
it rejects a stop, shutdown or reset event. the final kernel deliberately
halts with the vm still in qemu's running state. no claim of continuing
service after the test is implied.

timestamps are microseconds from the observer's monotonic clock, taken
when reading the logs. uart lines may arrive in batches. a deliberate
pit delay of about two seconds before each jump permits inspection.
these timings cannot measure downtime. replay checks consistency of the
recorded observations. repeat the vm run to inspect memory independently.

a second boot with one changed byte in the beta template reaches the
first acknowledgment and halts before the jump. this exercises corruption
detection. failure recovery, authentication and rollback are outside
the test. the two builds are trusted and share one abi. interrupts are
masked, device access is polled and only this pair of cooperative tasks
and this isolated tcp exchange are supported. general-purpose kernel
upgrades, arbitrary processes and bare-metal replacement remain open.

## reproduce

from the repository root with python 3.10 or later, check the saved run
and 18 modified copies without booting any vm.

```sh
make host-replay
```

for fresh runs on linux amd64, use gcc with freestanding -m32 support,
gnu binutils with elf_i386, go 1.23 or later, xz, static busybox with
cpio, ip and stty, and qemu-system-x86_64 with tcg. the linux guest
requires a matching x86-64 kernel and compressed tun module. the capture
used 6.12.107+deb13-cloud-amd64. use the matching module directory for
the selected kernel. only ordinary local files and disposable vms are used.

```sh
export KERNEL=/path/to/vmlinuz
export MODULES=/path/to/lib/modules/kernel-release
export BUSYBOX=/path/to/static/busybox
export QEMU=/path/to/qemu-system-x86_64
test -f "$MODULES/kernel/drivers/net/tun.ko.xz"
make host-swap
python3 -u -m host.run --save /tmp/theseus-new.json
python3 -m host.verify /tmp/theseus-new.json
```

the make target includes the mock uart tests, 261 sha256 comparisons,
a positive run and the corrupted-image boot. the optional save command
performs a fresh positive run and requires a new filename.
