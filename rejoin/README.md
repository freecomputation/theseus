# the computation returns to the processor that ran linux

[watch the 63-second terminal run](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-cpu-reuse-720p.mp4) · [asciicast](results/theseus-cpu-reuse.cast) · [registers, packets and program state](results/recorded.json)

linux ran the first 777 steps on cpu 1 and halted. theseus on cpu 0
continued to step 1,554, saved the state and restarted cpu 1 under
theseus. cpu 0 then parked. cpu 1 finished the computation, answered
the original tcp client and resumed the amd64 checksum program.

**cpu 1 was reinitialized. the virtual machine stayed up.** this is
a two-processor qemu experiment with a prestarted receiver and an
external test harness. the server ran without kexec or another firmware
boot. cpu 0 remained the bootstrap processor throughout. the linux
kernel's memory remained allocated. this experiment does not establish
in-place replacement of a general-purpose host, transparent migration
of arbitrary processes or physical hardware operation.

the [follow-up experiment](../autonomous/) moves the three handoff
decisions inside the server vm and tests recovery from a damaged copy.

## what to watch

the [recording](results/theseus-cpu-reuse.cast) comes from a bash
pseudoterminal. it shows the build, two real qemu processes and live
measurements at original speed. the report pair is visible together
at 0:45. read the rows from top to bottom.

| observation | recorded value |
| --- | --- |
| linux cpu 1 checkpoint | ccm step 777, pc 5. native pc `0x602a9f` |
| first tcp report | port 48999, send next 1577485005, receive next 2958778388 |
| linux halt | `HLT=1`, `IF=0`, kernel instruction pointer `0xffffffff8764dbf7` |
| theseus cpu 0 checkpoint | ccm step 1554, pc 2 |
| theseus cpu 1 completion | ccm step 4003, pc 6, sum 500500 |
| second tcp report | port 48999, send next 1577485080, receive next 2958778427 |
| resumed utility | `550632860 65536` matched a separate host `cksum` |

linux prints `reboot: System halted` for the halt command of
`reboot(2)`. the virtual machine stays running after that message.
the [observer](watch.py) checks the two cpu indices, qemu object paths
and host thread ids before and after. qmp reports no reset, stop or
shutdown. the [archive test](archive.py) checks the observed instruction
pointers against the exact two receiver builds. the wait addresses
are in the serial polling loop. the parked addresses follow the
corresponding halt instructions.

## transfer protocol

the [bootstrap](boot.S) places linux on the application processor
with apic id 1. linux enumerates this as its sole online logical cpu,
number 0. all cpu numbers in the demonstration refer to the virtual
hardware ids. the linux boot log can identify the unusual initial
apic id as a crash-kernel topology. the boot path enters the protected
mode entry point of the bzimage directly. the second startup page at
`0x9000` is reserved in the linux memory map.

the [earlier departure experiment](../retirecpu/) used a fixed
wait. here the harness reads registers and memory over qmp and sends
three one-byte permissions over an isolated third serial port. the
harness cannot complete the transfer by replaying a checkpoint over
that port. the [guest code](cpu.h) accepts only the next control byte.

| gate | observed condition | permitted operation |
| --- | --- | --- |
| a | cpu 1 halted in linux with interrupts masked. initial mailbox and reserved startup page checked | cpu 0 accepts the checkpoint and runs the ring 3 ccm interpreter |
| b | cpu 1 still halted at the same linux registers. the 136-byte state at `0x120f1008` matches step 1554 | cpu 0 issues init and a startup ipi to cpu 1 only, then parks |
| c | cpu 0 halted. cpu 1 running the 32-bit receiver with paging off | cpu 1 continues to completion, sends report 2 and resumes the native frame in long mode |

the [runner](../retirecpu/run.py) reads both the middle snapshot and
the final snapshot at `0x120f2000` after completion. the [verifier](verify.py)
recomputes them from the program and nonce. it aligns the private
serial packet capture to the server clock to check that the first
exchange precedes retirement and the second occurs after gate c.
the first tcp endpoint is implemented in go, the second in c. a
separate linux client uses one kernel tcp socket throughout. the
second report binds the ccm result to the prior report and a fresh
challenge. native completion is checked separately using the
[frame, live counters and checksum](../retirecpu/core/README.md).

## independent runs

| linux | final ccm step | sum | cksum over 65,536 bytes | peer port | gap between reports |
| --- | ---: | ---: | ---: | ---: | ---: |
| [6.12.107, recorded](results/recorded.json) | 4,003 | 500,500 | 550632860 | 48999 | 257.078 ms |
| [6.12.107](results/full-107.json) | 5,351 | 894,453 | 2369608167 | 37643 | 281.404 ms |
| [6.12.117](results/full-117.json) | 8,199 | 2,100,225 | 3001357368 | 47145 | 299.478 ms |

each input is derived from a fresh nonce. each trace contains one
handshake, two reports and no fin or reset during observation. the
interval measures complete reports at the serial relay and includes
execution, scheduling and transport. it is not a kernel-switch timing
benchmark. the [ccm-only run](results/ccm.json) also passed.

three further runs sent an invalid byte at [gate a](failures/a.json),
[gate b](failures/b.json) or [gate c](failures/c.json). each stopped
before its next operation. none produced a final snapshot. this is
failure detection. automatic rollback after linux halts remains open.
offline verification also rejected 212 altered copies across the four
successful captures.

## reproduce

from the repository root, with python 3.10+ and posix `cksum`, replay
the archived tests without starting a guest.

```sh
make check-rejoin
```

for a live run use the [same build inputs](../retirecpu/README.md#reproduce)
as the previous experiment. qemu 10.0.13 with multi-threaded tcg, gcc
14.2 and binutils 2.44 produced these records. use a fresh result path.
the bootstrap and the guest programs are for this disposable topology
only. run the python harness from the build machine.

```sh
make rejoin RUN=build/live
python3 -um rejoin.run --ccm-only -o build/live/ccm.json
python3 -m rejoin.verify build/live/*.json
python3 -um rejoin.refuse --save build/refusals
python3 -m rejoin.refuse --check build/refusals
```

to capture a new black-on-white terminal video, leave
`build/rejoin.json` unused. the renderer requires dm mono and ffmpeg
with libass and libx264.

```sh
python3 -um demo.record --rejoin build/rejoin.cast
python3 -m rejoin.verify build/rejoin.json
python3 -m capstone.film --cast build/rejoin.cast build/rejoin.mp4
```

> “The operating system is a temporary condition of a computation’s existence.”
>
> — freecomputation
