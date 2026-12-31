# direct os replacement on an emulated x86 machine

[recorded events](results.json) · [replay](verify.py) · [rejected image](rejected.log)

one qemu machine boots once. two freestanding i386 builds of a minimal
research os alternate on that machine. each installation changes the
kernel, the read-only root and the ring 3 init program together.
a second vm runs an ordinary linux tcp client. the emulator and the
physical operating system underneath it stay in place.

## follow one run

| kernel | base | paging | ccm step | stream accumulator | client port |
| --- | --- | --- | ---: | ---: | ---: |
| alpha | 0x200000 | off | 777 | 3467244113 | 60381 |
| beta | 0x400000 | on | 1554 | 3758409610 | 60381 |
| alpha | 0x200000 | off | 2331 | 2160935429 | 60381 |
| beta | 0x400000 | on | 3108 | 3127841823 | 60381 |
| alpha | 0x200000 | off | 3885 | 2244785837 | 60381 |
| beta | 0x400000 | on | 4003 | 821292187 | 60381 |

the peer saw one syn, one syn-ack, six reports and no fin or rst through
the final check. each report binds the prior receipt, generation, kernel
digest, 136-byte ccm state, client challenge, stream result and root
image digest.
the client generates new input after every report. the harness replays the
ccm program and the rolling fnv-1a calculation independently.

a [second trial](results-117.json) with a 6.12.117 linux peer reached
the same ccm result on port 41719, with new challenges and a final
accumulator of 778218527. both runs used identical system images.

## how the handoff works

1. a [multiboot loader](boot.S) installs alpha once. both linked kernel
   images and both task templates are already in ram. the loader has no
   dispatch loop. each [kernel](kernel.c) checks its image, sets up its
   own stack, gdt, idt and tss, and starts its own [ring 3 init](init.S).
   each [4 kib root](root.py) contains a fixed directory and just two
   files, `etc/os-release` and `sbin/init`. the kernel reads both.
   init selects a [workload task](tasks.S) through the interrupt gate,
   receives a mask of completed requests and selects the other task.
   only the two workload tasks cross to the next system.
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
   128 kib runtime slot including the old stack, root and init pages,
   then loads the replacement init to resume the tasks.
   pristine templates remain available for later installations.

## independent observations and controls

the [runner](run.py) launches qemu with one virtual cpu, no network card,
no disk and reboot disabled. a private socket links the two emulated
serial ports. the linux peer uses tun and a single connect call.
the machine under test receives no qmp command to switch kernels.

the observer reads registers and physical memory after each acknowledged
report. it checks the ring 0 instruction pointer, paging mode, page
directory, active binary including the root, the separate init code
page and all 131,072 bytes of the other slot.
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
the test. the two builds are trusted and share one abi. hardware interrupts are
masked, device access is polled and only this pair of cooperative tasks
and this isolated tcp exchange are supported. general-purpose kernel
upgrades, arbitrary processes and bare-metal replacement remain open.

## reproduce

from the repository root with python 3.10 or later, check the saved run
and the repeat trial plus 21 altered copies of each without a vm.

```sh
make host-replay
```

for fresh runs on linux amd64, use gcc with freestanding -m32 support,
gnu binutils with elf_i386, go 1.23 or later, xz, static busybox with
cpio, ip and stty, and qemu-system-x86_64 with tcg. the linux guest
requires a matching x86-64 kernel and compressed tun module. the first capture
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

## render the demonstration

[download the compact video](../downloads/theseus-host-swap-720p.mp4)
(88 seconds, silent h.264, 1280 × 720, 1,940,066 bytes).
the walkthrough begins at 0:12, the original-speed event replay at
0:46 and the separate linux trial at 1:12.

the [video renderer](film.py) validates the [timed trace](results.json)
and [linux log](../userspace/run-a.log) before composing the film. it
uses ffmpeg with libass and libx264 and the inter, dm mono and liberation
serif fonts. choose an unused output filename.

```sh
python3 -m host.film theseus-host-swap.mp4
```

the first replay runs at half speed. the second uses the original
observer timestamps. both show the same trial. long log lines are
abbreviated for legibility. the linux pivot is a separate log excerpt.
the film ends with the commands to inspect the capture or repeat the
experiment. the recorded build used gcc 14.2.0, binutils 2.44, go
1.24.4 and qemu 10.0.13. compiler changes can alter image digests.


to make a smaller copy of a fresh render, run

```sh
ffmpeg -i theseus-host-swap.mp4 -vf "fps=12,scale=1280:720:flags=lanczos" \
  -c:v libx264 -threads 4 -crf 19 -preset veryfast -pix_fmt yuv420p \
  -movflags +faststart theseus-host-swap-720p.mp4
```
