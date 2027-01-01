# the server vm coordinates its own handoff

[watch the 111-second recording](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-autonomous-720p.mp4) · [raw terminal session](theseus-autonomous.cast) · [first run](plain/recorded.json) · [second run](results/recorded.json)

linux halted on cpu 1 after step 777. theseus on cpu 0 continued the
same ccm computation to step 1,554 and restarted cpu 1 under theseus.
cpu 1 finished the computation and resumed a suspended amd64 checksum
program. the server vm stayed up throughout. **the guest made all three
decisions that previously required [permission from the host](../rejoin/).**

the [next experiment](../reclaim/) also reuses the former linux ram.

## two runs in the recording

- **0:00 · monitor disabled.** the server runs alone with qmp disabled,
  no monitor, no network peer and standard input connected to /dev/null.
  the [console record](plain/recorded.json) shows 4,003 steps, a sum of
  500,500 and a checksum of 3429396172 over 65,536 bytes. this run has
  no independent register samples.
- **0:44 · observed recovery.** the [second server](results/recorded.json)
  runs with a separate linux tcp client. a deliberate bit flip damages
  the first copy of the state at step 1,554. cpu 0 rejects it and copies
  the live state again. cpu 1 completes the computation, answers on the
  same connection and resumes the checksum program. an independent run
  matches its checksum of 2901401379. qmp observes the processors and
  memory without authorizing any transition.
- **1:45 · closing quotation.** the terminal prints [the text](../demo/quote.txt).

the video replays a bash terminal at its original speed, including
build and boot time. the [archive check](archive.py) compares the
terminal output with both runs. each run has its own input nonce.

## what authorizes the transfer

1. the [bootstrap](../rejoin/boot.S) starts a resident receiver on
   virtual cpu 0 and linux on virtual cpu 1. linux calls its sole
   online processor logical cpu 0. this report uses virtual hardware ids.
2. before launch, the [runner](wiring.py) connects the linux console
   on com1 directly to com3 with a socket pair. the parent closes both
   descriptors after launch. linux publishes the checkpoint in shared
   memory, prints its digest and a halt request, drains the serial
   console and requests a system halt.
3. the [receiver](console.h) checks the digest against the committed
   header and requires the request and timestamped kernel line
   `reboot: System halted` in order. it waits 1.2 billion timestamp
   counter ticks and checks the seal again. it independently checks
   the program counter and four ccm registers at steps 777 and 1,554.
4. cpu 0 keeps the live state on its stack while [publishing](check.h)
   a copy at `0x120f1000`. it compares every byte, verifies the native
   frame and checks the startup code at `0x9000`. the fault build flips
   bit 0 of byte 103 on the first attempt. a mismatch preserves the
   rejected copy at `0x120f3000` and permits one retry. a second mismatch
   stops the transfer. the [verifier](verify.py) checks the exact
   difference between the rejected and accepted copies.
5. cpu 0 issues init and a startup ipi to cpu 1 only, then parks.
   cpu 1 runs theseus and finishes the ccm program. in the tcp trials
   it answers the client before resuming the [stock netbsd utility](../retirecpu/core/README.md).
   the second report commits to the ccm result. the checksum is tested
   separately.

**the kernel prints its halt line before its final halt instruction.**
a console message and a delay cannot prove that a processor has stopped.
in the five instrumented runs, the [observer](watch.py) sampled cpu 1
halted with interrupts masked before adoption and again with unchanged
registers at step 1,554. it then observed cpu 0 parked while cpu 1
executed theseus, followed by both processors parked. the virtual cpu
identities remained stable and no vm reset, stop or shutdown was observed.
two additional waits of 600 million ticks each allow observation on
either side of the per-processor restart.

## tcp and native execution

the linux client retained one kernel socket. the server transferred
user-space tcp state from go to c over the handoff. a host relay
carried the private serial network traffic. every trace has one syn,
one syn-ack, two complete reports and zero resets or fins during the
observation period.

| linux and capture | first copy | final ccm step | sum | cksum over 65,536 bytes | report gap |
| --- | --- | ---: | ---: | ---: | ---: |
| [6.12.107](results/full-107.json) | intact | 5,351 | 894,453 | 4119651464 | 1.637900 s |
| [6.12.117](results/full-117.json) | intact | 5,863 | 1,073,845 | 2547707488 | 1.695099 s |
| [6.12.107](results/retry-107.json) | rejected | 8,199 | 2,100,225 | 496923691 | 1.450076 s |
| [6.12.117](results/retry-117.json) | rejected | 8,711 | 2,370,753 | 3006344186 | 1.537785 s |
| [6.12.107, recorded](results/recorded.json) | rejected | 4,003 | 500,500 | 2901401379 | 1.588640 s |

the interval between reports includes computation, deliberate waits,
scheduling and transport. service downtime cannot be inferred from it.

the other five cases ran without a monitor or peer. all three native
runs completed on [6.12.107](plain/linux-107.json),
[6.12.117](plain/linux-117.json) and the [recorded server](plain/recorded.json).
a [missing release](failures/omit.json) and a [wrong digest](failures/wrong-digest.json)
each stopped adoption. offline checks rejected 288 altered instrumented
records and 89 altered console records.

## limits

this experiment uses a disposable two-processor qemu pc and trusted
guest code. the digests check consistency. the receiver is already
running when linux halts. the vm avoids kexec and a machine reboot,
but cpu 1 is reinitialized and linux memory remains reserved. recovery
covers one damaged staged copy while cpu 0 still owns intact state.
rollback to linux, recovery after the startup ipi, arbitrary process
migration, general-purpose host replacement and physical hardware
validation remain open.

## reproduce

from the repository root, replay all ten cases with python 3.10+ and
posix `cksum`. the first command only checks this experiment. the
second runs all repository replay suites.

```sh
make check-autonomous
make check-all
```

for fresh runs, use the [linux, netbsd and build inputs](../retirecpu/README.md#reproduce).
the tcp client needs the matching tun module. use a fresh output path
for each run. to change linux releases, change both KERNEL and MODULES.

```sh
python3 -um autonomous.standalone --native -o build/no-monitor.json
python3 -m autonomous.standalone --check build/no-monitor.json
python3 -um autonomous.run --initial 1337 -o build/pass.json
python3 -um autonomous.run --retry --initial 2049 -o build/retry.json
python3 -m autonomous.verify build/pass.json build/retry.json
python3 -um autonomous.refuse --save build/invalid
python3 -m autonomous.refuse --check build/invalid
```

to record both trials, leave `build/s.json` and `build/auto.json`
unused. rendering requires dm mono and ffmpeg with libass and libx264.

```sh
python3 -um demo.record --autonomous build/session.cast
python3 -m capstone.film --cast build/session.cast build/session.mp4
```

> “The operating system is a temporary condition of a computation’s existence.”
>
> — freecomputation
