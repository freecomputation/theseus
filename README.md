# theseus

**[The Mathematics of Computational Continuity](paper/continuity.pdf)** · Free Computation · [reading guide and source](paper/) · [research index](https://freecomputation.org/#research)

[download theseus.iso](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus.iso) · [boot in QEMU](boot/) · [SHA-256](downloads/theseus.iso.sha256)

**[How much does a fault-tolerant handoff cost?](paper/handoffs.pdf)** · six-page supplement covering experiments 32 through 35

**[closing report · experiment 49](closing/)** · [paper (PDF)](closing/Theseus-Closing.pdf) · [criterion](closing/criterion.md) · [tests and traces](closing/testing.md) · [website](https://freecomputation.org/closing.html)

two histories can produce identical application reports and leave different
device values. preserving the last full report and a visible device bit
requires exactly 43 logical bits for this bounded service. the QEMU trials
covered 624 publisher deaths, 101 races and 24 transfers between hosted jobs.
native linux processes on hosted x86-64 and arm64 VMs reproduced the
failure tests. [physical validation remains open](closing/metal/).

**[experiment 48 · what must survive replacement?](future/)** · [proof](future/proof.md) · [QEMU evidence](future/testing.md) · [interactive example](https://freecomputation.org/future.html)

the successor must distinguish any two histories that can produce different
future replies to the same requests. with the cut number unavailable, the
theseus workload needs 42 bits for a full report or for one particular
yes-or-no test, and 7 bits for halt alone. theseus and linux matched
uninterrupted execution through 3,600 alternating handoffs and 12 transfers
where the sending VM exited before its successor booted.

**[experiment 47 · guessing one bit after two blind updates](quantum/)** · [proof](quantum/proof.md) · [results](quantum/results47.txt) · [interactive example](https://freecomputation.org/quantum.html)

in a separate mathematical game, a reader guesses one of three updated bits.
with uniform inputs the optimal mean is 69.25% for an ideal qubit and 58.33%
for a classical bit per link. neither can guarantee every answer.
the [software tests](quantum/hardware.md) used no live quantum processor.
experiment 46's exact handoff bounds are unchanged.

**[experiment 46 · what does an unplanned handoff cost?](continuity/horizon.md)** · [QEMU evidence](continuity/horizon-tests.md) · [interactive example](https://freecomputation.org/horizon.html)

for a machine with d indices and one bit, three planned transfers already
require the same peak capacity as unlimited transfers. if the first
transfer uses just one bit, a later relay can need d bits even though
the machine has only 2d possible states.

**[experiments 44–45 · can the successor hand off again?](continuity/)** · [theorems](continuity/theory.md) · [QEMU record](continuity/results.txt) · [interactive example](https://freecomputation.org/delegation.html)

one bit can suffice for a single replacement while repeated replacement
requires an arbitrarily large message. the finite compiler calculates
both minima for small protocols and emits Rust and C transition tables.

**[experiment 43 · replacing the journal](relay/journal.md)** · [evidence](relay/results43.txt) · [research article](https://freecomputation.org/journal.html)

the original guest, witness, controller and journal can all retire.
a separate runner resumed from the transferred evidence. two distinct
histories also produced identical reports from the second request onward
and identical final disks. [what the successor needs to know](relay/journal.md#the-question-and-its-scope)

**[experiment 42 · replacing the witness](relay/replacement.md)** · [trial record](relay/results42.txt) · [research article](https://freecomputation.org/witness.html)

the process checking and committing each result can itself be replaced.
theseus and linux remain booted while fresh workers recover from a surviving
sqlite journal. the controller and storage remain trusted.

**[experiments 37–41 · from adaptive reads to cross-OS continuity](relay/)** · [trial record](relay/results.txt) · [independent audit](relay/audit.py)

theseus and linux alternated ownership 600 times across three workloads.
in separate tests, linux recovered from 115 losses of the theseus guest.
a trusted external witness checked each proposal and owned the output
journal. the [inspection proofs](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/probes.md)
establish when 17, 48 or 49 bit probes are needed.

[experiment 36 · reading the last bit only when necessary](lazy.md) · [interactive example](https://freecomputation.org/last-bit.html) · [158-boot results](lazy-results.txt)

the sender still writes seven bytes. in 1,200 handoffs the receiver
skipped 612 final byte loads while preserving the required behavior.
a tentative repair in the first six bytes forces the remaining read.

[experiment 35 · two faults at once](split.md) · [144-boot results](split-results.txt)

the receiver recovered a damaged frame and a wrong starting estimate
together in 1,200 handoffs. six bytes suffice for that correction.
one extra bit guarantees rejection of every two-bit message error.
the shorter format could still finish one request early with the
correct final sum.

[experiment 34 · correcting the receiver’s assumption](side.md) · [104-boot results](side-results.txt)

the receiver can be wrong about which kernel started the run.
a six-byte handoff corrected 600 wrong phase estimates and, in separate
runs, 600 single-bit faults. a wrong estimate and one damaged frame bit
together caused rejection. the sender still needs the true generation.

[experiment 33 · one trusted bit](phase.md) · [83-boot results](phase-results.txt)

a known starting owner and strict alternation let six bytes correct
one flipped bit and reject every two-bit error. without that information
the minimum is 49 bits. the wrong-start control finished one request
early with a perfectly intact frame and the expected final sum.

[experiment 32 · correcting the handoff](shield.md) · [53-boot results](shield-results.txt)

six bytes carried the complete ready report without a checkpoint or a
recovery read. both kernels corrected every one of 600 injected single
errors. a two-bit control still reached 500,500 with 100 wrong reports.

[experiment 31 · reclaiming the residual](ring.md) · [38-boot results](ring-results.txt)

a four-byte circular buffer served 600 live switches across six runs.
the peer checked guest memory before recovery and after reclamation.
the prior checkpoint and disk still supply information.

[experiment 30 · exact-width handoffs](packed.md) · [31-boot results](packed-results.txt) · [continuum of rates](continuum.md)

1,200 packed replacements matched their uninterrupted references in
QEMU. the width sweep used every field size from 1 to 32 bits and
filled 204 bytes exactly. run `make check-exchange`.

[experiment 29 · live recovery from disk](live.md) · [checked rows](exchange/live.csv) · [16-boot results](live-results.txt)

both rust kernels recovered the latest request from a prior checkpoint,
command, IDE read and residual bits. four switching runs matched their
references across 400 handoffs. run `make check-exchange`.

[experiment 28 · what the disk reveals](residual.md) · [100 alternate requests](exchange/residual.csv)

given a checkpoint one request behind, the command and the completed
write, the receiver needed 22–32 additional bits on the exchange trace.
every cut admitted identical disk bytes with different stream reports.

[experiment 27 · exchanging two kernels](exchange/) · [results](exchange/results.csv) · [research record for 23–27](exchange/record.md)

two freestanding rust kernels alternate in one qemu guest. four runs
of 100 replacements each matched both uninterrupted kernels at all
101 reports. a 16-byte frame carries 42 bits of task and cursor
information plus padding, a check word and a tag. run `make check-exchange`.

[experiments 25 and 26 · deriving and generating a minimum handoff](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/synthesis.md) · [compiler results](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/synthesis.md)

the generated [three-bit device codec](exchange/rotor.rs) runs in both
kernels. it represents eight observable positions for 16 internal states.

[experiment 24 · observable equivalence](equivalence/) · [Lean induction](equivalence/Simulation.lean) · [information bounds](equivalence/Private.lean)

the model preserves every committed report across changes of owner.
its receiver needs 35 bits at a known generation from 7 through
100, or 42 bits across all 100 live boundaries without that knowledge.
these counts assume no other history is available before reporting.

[experiment 23 · bounded TCP handoff](minimal-tcp/) · [capture](minimal-tcp/results/live/) · [partial output](minimal-tcp/results/payload/)

the bounded endpoint needs 22 bytes of TCP information given its
application context. two live runs used a 338-byte control record
instead of 460 bytes, each with 100 switches on one TCP connection.
run `make check-minimal-tcp` to replay all five captures.

[experiment 22b · recovering an unknown write position](recovery/) · [write traces](recovery/results.csv)

a fresh process resumed at the exact next sector in 112 trials.
six controls produced the same final file while rewriting completed
bytes. run `make check-recovery` on linux to compare the offsets.

[experiment 22 · unfinished writes](pending/) · [measurements](pending/results.csv)

after the first 512 bytes of a 4,096-byte write, a fresh process
finished the request with the remaining 3,584 bytes and the surviving
disk. clearing one bit made two different requests indistinguishable
at every tested boundary.

[experiment 21 · repeated processor ownership](repeat/) · [first traces](repeat/results/) · [replication](repeat/replicate/)

eight two-processor qemu boots completed 800 slices of the ccm sum
program. two delayed trials rejected 198 obsolete attempts while a
new generation was open. run `make check-repeat` with rust and go
to verify both series.

[experiment 20 · startup failure and late arrival](fence/)

[experiment 19 · recovery on the restarted processor](quorum/) · [engineering paper](quorum/Theseus.pdf)

[watch memory reuse · 1 min 20 s](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-ram-reuse-720p.mp4) · [raw terminal](reclaim/theseus-ram-reuse.cast) · [measurements and reproduction](reclaim/)

**theseus reused the linux processor and reclaimed 255 MiB of guest
ram. the computation continued on the same tcp connection.**

linux halted on cpu 1 at step 777. theseus on cpu 0 continued to
step 1,554, rejected a damaged checkpoint copy and retried from live
state. it restarted cpu 1 under theseus. cpu 1 cleared and verified
65,280 pages, used five for the computation and mapped 160 for the
suspended amd64 checksum program. the recording shows the final
result at step 4,003 and the [memory readback](reclaim/results/recorded.json).
the interval between tcp reports was 4.230 seconds.

the two-processor server vm stayed up without kexec or a machine
reset. theseus was running before linux halted. the guest made the
handoff decisions. a separate observer checked cpu registers and
memory. physical hardware and general-purpose host replacement
remain open.

## additional terminal demonstrations

[watch the handoff · 1 min 51 s](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-autonomous-720p.mp4) · [raw terminal](autonomous/theseus-autonomous.cast) · [measurements and reproduction](autonomous/)

the first demonstration of guest-controlled processor reuse includes
a monitor-free run without a peer and an observed tcp run. it leaves
the former linux memory in place.

[watch cpu reuse · 63 s](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-cpu-reuse-720p.mp4) · [raw terminal](rejoin/results/theseus-cpu-reuse.cast) · [measurements and reproduction](rejoin/)

in this earlier run the host harness checked processor state and
sent three one-byte permissions to advance the handoff.

[linux halts, theseus continues · 60 s](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-cpu-retirement-720p.mp4) · [terminal session](retirecpu/results/theseus-cpu-retirement.cast) · [evidence](retirecpu/)

in this earlier experiment the linux processor stays halted. theseus
completes the workload on a reserved second processor.

[three kernels and 100 switches · 2 min 13 s](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-capstone-720p.mp4) · [raw terminal session](demo/results/theseus.cast) · [reproduce both trials](demo/README.md)

a native compression job survived 100 direct switches between two
builds of a research operating system. one linux client connection
stayed open through all 101 reports, eight deliberate packet drops
and three failed transfers. the final 131,118 compressed bytes matched
a separate linux run exactly.

in a separate experiment, one tcp connection and a portable computation
crossed **linux → theseus → netbsd** in a single server vm. linux used
kexec, a software kernel restart. the 100 direct switches used neither
kexec nor a machine reset. the physical host stayed in place throughout.

theseus uses two sibling projects.
[theseus-ccm](https://github.com/freecomputation/theseus-ccm) provides
the checkpointed reference computation.
[theseus-csm](https://github.com/freecomputation/theseus-csm) provides
the virtual machines, checkpoint records and swappable block driver.

## milestones 11–19

| milestone | demonstrated scope |
| --- | --- |
| 11 · native execution | [one unchanged static elf](native/) runs on linux and both research kernels. timer interrupts suspend it inside native instructions |
| 12 · live tcp | [both queues](flight/) move at every switch. the receiver gets each application record once, despite retransmissions |
| 13 · linux departure | [linux halts](retirecpu/) without kexec. [theseus reuses the same virtual cpu](autonomous/) after a per-cpu init and startup ipi. the [three-kernel path](bridge/) uses kexec |
| 14 · three kernels | [ccm runs on all three](bridge/README.md#one-tcp-connection-through-all-three-kernels). a stock netbsd cksum frame travels suspended through the middle stage. the client stays connected |
| 15 · automatic recovery | [three pre-commit failures](capstone/README.md#rollback-before-commit) return control to the previous kernel for a clean retry. [after linux halts](autonomous/results/recorded.json), cpu 0 repairs a damaged staged copy before restarting cpu 1 |
| 16 · physical hardware | [standalone bios cd](bare/) tested on three emulated cpu models. a physical run remains open |
| 17 · replace the coordinator | [each incoming kernel](capstone/README.md#what-moves) takes over the transfer state and erases the outgoing coordinator, stack and mailbox. trusted templates and a common protocol remain. in a separate [linux handoff](autonomous/), the guest makes all three transfer decisions |
| 18 · reclaim guest memory | [theseus clears the 255 MiB high ram region](reclaim/), reuses 165 pages for ccm and the native program, and stops if readback fails |
| 19 · checkpoint repair | [the restarted processor](quorum/) recovers a damaged header from a matching pair. three different copies stop dispatch |

run `make check-all` from the repository root to replay the captures
and run the negative controls without starting a vm. this requires
python 3.10+, make, gcc and cksum. see [the 100th handoff](capstone/)
for live experiments, packet evidence and timing limits.

## direct os handoff without a vm reboot

[experiment and build](host/README.md) · [timed capture](host/results.json) ·
[image rejection](host/rejected.log) · [render the demo](host/README.md#render-the-demonstration)

two builds of a minimal x86 os exchanged control five times on one
emulated machine. each change installed a new kernel, a two-file
read-only root and its init. alpha uses segmentation and beta enables
paging. each init chooses a different task order.
two ring 3 tasks retained their execution state. a separate linux vm
kept one tcp connection open through all six reports. theseus-ccm
finished at step 4,003. the monitor checked the cpu, active image and
empty alternate slot after each report. the handoffs used direct jumps
with no firmware restart, snapshot restore or qemu reset.

this replaces the os **inside the emulated machine**. the physical
host os stays in place. the builds share a handoff format and pause the
tasks at defined points. the experiment does not install over an
existing general-purpose kernel.

```sh
make host-replay
make host-swap
```

## tcp continuity across warm and cold os swaps

[four recorded trials](relay/results/) · [evidence checker](relay/evidence.py) ·
[native instruction boundaries](preempt/README.md)

each trial alternated linux and netbsd five times under a stock netbsd
cksum computation. one linux client socket survived each trial. the
server transferred a small userspace tcp endpoint at an acknowledged
boundary. warm runs restored prepared images. cold runs rebooted the
server vm into the next os. both starting orders passed in each mode.

```sh
make replay
python3 -m unittest relay.evidence_test
```

## linux root and init replacement

[separate linux experiment](userspace/README.md)

two diskless vm runs changed root filesystems and replaced pid 1's
executable. the same worker and established socket survived, including
136 unread bytes. each trial kept its original linux kernel.

## milestone 9 · replace the guest os in one vm

[how it works and how to run it](docs/swap.md) ·
[utility runs](docs/swap-stock.log) · [compression run](docs/swap-stream.log)

one amd64 vm switches between linux and netbsd during a computation.
each switch replaces the guest kernel, memory, root environment and
userspace with a prepared image. qemu pauses execution during the swap.
the new guest verifies the checkpoint on a separate work disk and
resumes the application at its next read.

in the compression run, the first linux guest produced 16,392 bytes
before the first switch. netbsd continued the same stream. after five
handoffs and an extra round trip to test replay rejection, the compressed
bytes matched an uninterrupted run exactly.

this requires a host controller and a supported application runtime.
it does not replace the host os or preserve arbitrary guest processes.

```sh
make swap
make swap-stream
```

## milestone 8 · stock netbsd executables

[results and guest logs](stock/results.md) · [reproduce the experiment](stock/README.md)

two prebuilt amd64 utilities from the netbsd 11.1 base set,
`wc` and `cksum`, run across linux and netbsd without changes to their
executable files. each job crosses kernels five times. the controller
checks the result against a normal run under netbsd and a separate
host calculation.

the compatibility runtime provides a narrow set of library calls for
each pinned binary. it saves the stack, live registers and writable
state when a read needs more input. a fresh process on the receiving
guest resumes that read. execution pauses during the transfer.

```sh
make stock-vm
make retire
```

the retirement test goes further. it stops and removes each sending
vm and its scratch disk before booting the next guest. a host
controller retains the verified checkpoint between guests.

## milestone 8 · native compression across linux and netbsd

the original experiment moves a running compression job between linux
and netbsd on amd64. it uses mark adler’s
[zpipe](https://github.com/madler/zlib/blob/v1.3.1/examples/zpipe.c)
and zlib 1.3.1 with unchanged source. the application calls ordinary
`fread` and `fwrite`. a small runtime handles the transfer when a
read needs more input.

the first handoff comes after 32,771 bytes. zpipe has already read
two 16 kib blocks and three bytes of a third. the next process must
finish that same read using the saved stack, heap, registers and
compression dictionary. six input chunks produce one compressed stream.
the test compares every output prefix with a continuous run and
decompresses the final stream to verify every input byte.

[results and logs](docs/results.md) · [run the tests](docs/run.md) ·
[how state moves](docs/design.md)

## scope of the earlier experiments

the original compression experiment removes application-defined checkpoints from the
[previous native task](https://github.com/freecomputation/theseus-csm/tree/main/integration/continuation).
it still requires a custom link step, fixed addresses and a supported
input boundary. the old process exits, both kernels remain up and a
new local process resumes the suspended call. execution pauses.

the stock tests remove the application relink step. they still need
a specific profile for each binary, fixed addresses and a supported
input boundary. the later tcp experiments above cover one controlled
connection. arbitrary software and physical host replacement are untested.

## quote card

[![A computation can outlive the operating system that started it.](downloads/theseus-quote.png)](downloads/theseus-quote.png)

[download the quote card (png)](https://freecomputation.org/downloads/theseus-quote.png)

## license

[gnu affero general public license v3](LICENSE). upstream inputs retain
their own licensing terms and are supplied separately.

> “The operating system is a temporary condition of a computation’s existence.”
>
> — freecomputation
