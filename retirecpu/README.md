# linux halts, theseus continues

[watch the one-minute terminal run](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-cpu-retirement-720p.mp4) · [raw asciicast](results/theseus-cpu-retirement.cast) · [matching evidence](results/recorded.json)

linux stopped on cpu 0 of a diskless qemu pc. theseus on cpu 1
continued a computation, answered the same tcp client, then resumed
an interrupted amd64 utility. the server vm ran through the transfer
without kexec, another firmware boot or a machine reset.

this experiment reserves cpu 1 and its memory at boot. the receiver
is already waiting when linux starts. linux uses the halt command of
`reboot(2)`, which prints `reboot: System halted`. its cpu remains
parked and its memory stays in place. this is a cooperative transfer
between two kernels on one virtual machine. the [follow-up](../rejoin/)
reuses the former linux processor after a per-cpu restart. reclaiming
linux memory and running on physical hardware remain open.

## read the recording

| time | evidence |
| --- | --- |
| 0:00 | bash prints the qemu version and starts the build |
| 0:13 | the independent linux client starts |
| 0:25 | a second qemu process starts the two-cpu server |
| 0:37 | linux reaches step 777 and suspends `cksum` at pc `0x602a9f` |
| 0:38 | the first report arrives on port 35407. the monitor reads cpu 0 halted with interrupts disabled |
| 0:41 | theseus reaches steps 1554 and 4003. tcp sequence numbers advance on that port. the resumed utility returns 2769689231 over 65536 bytes |
| 0:42 | independent checks compare the stream, native frame and checksum. all 29 altered captures are rejected |
| 0:53 | bash prints the [closing quotation](../demo/quote.txt) |

the terminal is a real bash pseudoterminal. the recorder submits fixed
commands and captures output at its original timing. timestamps on
the left of the guest lines are observer seconds from the start of
server monitoring. the mp4 includes the build and boot waits. the
[session check](session.py) compares terminal rows with the raw data.

## what crossed the boundary

1. the [bootstrap](boot.S) starts the second processor once, before
   linux. the [boot parameters](boot.py) assign the first 256 mib of
   ram to linux, reserve the upper 64 mib and limit linux to cpu 0.
   linux logs to com1. the receiver logs to qemu debugcon.
2. the [linux init process](guest/main_linux.go) checks its disposable
   guest marker, cpu topology and tcg vendor. it writes a ccm snapshot,
   program, optional tcp checkpoint and native frame to a shared pci
   memory device. the final store publishes the commit marker. linux
   requests halt.
3. the [receiver](core/README.md) sees the marker and waits six billion
   timestamp-counter ticks. this gives linux time to halt. **the delay
   cannot guarantee ordering.** the [runner](run.py) requires a
   monitor observation of cpu 0 at privilege level 0 with `HLT=1`
   and `IF=0` while cpu 1 is running. it reads the mailbox and checks
   the receiver log again before accepting the observation. an early
   adoption fails the trial. the runner samples the same linux
   registers again at completion. these are discrete observations.
4. the receiver validates the mailbox and continues the ccm interpreter
   in ring 3. an independent linux vm uses a normal tcp socket. the
   server endpoint is implemented in [go](../internal/wire/) and
   [c](../bridge/core/tcp.h) over a private serial link. the receiver
   inherits its sequence numbers and challenge. the second report binds
   the final ccm state to the first report and the client's next
   challenge. it precedes the native result. no linux kernel socket
   object is migrated.
5. the receiver switches to long mode and resumes the pinned netbsd
   11.1 amd64 `cksum` executable with a small runtime. linux supplied
   32 kib before the checkpoint. the saved stack contains 16 kib still
   to process. the receiver supplies only the last 32 kib. the verifier
   checks the original frame, the receiver's input and output counters,
   stdout and a separate host `cksum` over all 64 kib.

the monitor reads registers, memory, machine events and status. it
never writes guest state or signals the receiver to start. the packet
relay copies serial bytes in both directions. the server has no disk
or external network. all code and guest inputs are trusted fixtures.
the checks detect inconsistent evidence, not forgery of a complete
experiment.

## results

| linux build | final ccm step | sum | cksum | client port | gap between reports |
| --- | ---: | ---: | ---: | ---: | ---: |
| [6.12.107, recorded](results/recorded.json) | 4,003 | 500,500 | 2769689231 | 35407 | 2.811355 s |
| [6.12.107](results/run-107.json) | 5,351 | 894,453 | 4158092533 | 53789 | 2.768868 s |
| [6.12.117](results/run-117.json) | 8,199 | 2,100,225 | 323247343 | 48477 | 2.791191 s |
| [6.12.117, ccm + native](results/native-117.json) | 4,007 | 501,501 | 3043945092 | — | — |
| [6.12.107, ccm + tcp](results/tcp-107.json) | 16,387 | 8,390,656 | — | 57089 | 2.784799 s |

each run uses a fresh identity. each packet trace contains
one handshake, two application reports and no fin or reset during
observation. the gap includes the intentional wait and guest execution.
it measures time between complete reports at the serial relay.

the [ccm-only run](results/ccm.json) finished at step 4,003. the
[corruption run](results/run-corrupt.json) changed byte 103 after
sealing the header. the receiver stopped before dispatch. the
[replay checks](verify.py) reject 172 altered copies across seven captures.

## where cpu 1 was executing

the [archive check](archive.py) binds each filename to the trial nonce,
workload, modes and linux release. it compares the recorded sha256
digests of `boot.elf`, the protected-mode linux payload and the receiver
with the known builds. the receiver addresses come from
`objdump -d core.elf` for both builds with gcc 14.2 and binutils 2.44.

| qmp sample | cpu 1 instruction range, inclusive | observed eip |
| --- | --- | --- |
| linux running | `0x120004f0–0x12000504` polling the commit marker | `0x120004f2` |
| linux halted | `0x12000530–0x12000547` waiting on the timestamp counter | `0x12000532` |
| receiver halted | instruction after `hlt` | `0x12000bc2` for ccm, `0x120012e2` with native resume, `0x12000122` on rejection |

only instruction starts within those loops are accepted. at the halted
linux sample the receiver was still waiting, before the adoption log
and dispatch. seven additional controls move this eip to `0x12000548`,
the first instruction after the wait. all seven fail even though the
address is inside the receiver image. the address checks apply only to
the archived builds. use `python3 -m retirecpu.verify` with a new
capture path for a fresh build.

## reproduce

from the repository root, replay the saved data with python 3.10+
and posix `cksum`. no vm or guest binaries are needed.

```sh
make check-retirecpu
```

for live runs use the [sibling repository setup](../docs/run.md), a
linux amd64 build machine, go 1.23+, gcc with 32-bit code generation,
gnu binutils, xz and static busybox with cpio. the recorded setup uses
qemu 10.0.13 tcg and a debian cloud amd64 bzimage. the cpu and memory
layout is specific to this qemu pc. supply absolute paths. `MODULES`
must contain `kernel/drivers/net/tun.ko.xz` for the same kernel.
`BASE` supplies [the pinned utility](../stock/fixtures.sha256).
no netbsd kernel or zlib source tree is needed for this experiment.

```sh
export QEMU=/path/to/qemu-system-x86_64
export BUSYBOX=/path/to/static-busybox
export KERNEL=/path/to/vmlinuz
export MODULES=/path/to/lib/modules/kernel-release
export BASE=/path/to/extracted-netbsd-amd64-base
python3 -um retirecpu.run -o build/ccm.json
python3 -um retirecpu.run --reject -o build/corrupt.json
python3 -um retirecpu.run --native --tcp --initial 1337 -o build/combined.json
```

run only the python harness on the build machine. the init program
and kernel are guest-only. each output path must be new. to record a
fresh session leave `build/cpu.json` unused. the renderer needs dm
mono and ffmpeg with libass and libx264.

```sh
python3 -um demo.record --retirecpu build/session.cast
python3 -m retirecpu.verify build/cpu.json
python3 -m capstone.film --cast build/session.cast build/session.mp4
```
