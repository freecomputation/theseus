# Experiment 20 · Startup failure and late arrival

Free Computation | Engineering addendum to [Experiment 19](../quorum/Theseus.pdf)

Can CPU 0 continue from step 1,554 when the processor that ran Linux
fails to acknowledge startup? Can an arriving processor still take the
work after CPU 0 has resumed?

## Protocol

Linux on CPU 1 publishes step 777 and halts. CPU 0 adopts the CCM task,
executes to step 1,554 and validates the staged checkpoint. It keeps its
own live execution context. After INIT it opens a single aligned 32-bit
word at 0x120f7000 in reserved memory. The startup interrupt normally
targets the existing vector at 0x9000.

[Both processors](owner.h) use an atomic compare-and-exchange from OPEN.
CPU 1's successful claim is its acknowledgement. It takes a separate
supervisor stack before the claim and can initialize shared descriptor
tables only after winning. CPU 0 polls for up to 600 million guest TSC
ticks and must win the same operation to return to the live interpreter.
A timeout alone grants no authority. Even if CPU 1 wins between the last
poll and CPU 0's attempt, CPU 0 loses and parks.

Only one transition out of OPEN is possible in this single publication.
The word stays closed through completion. A processor that fails after
winning can still stop progress. The protocol assumes coherent memory,
working atomic instructions and completion of the initial INIT sequence.

## Trial design

| Capture | Injection | Expected finisher |
| --- | --- | --- |
| [Normal](results/normal.json) | Send startup interrupt | CPU 1 |
| [Missing](results/missing.json) | Suppress startup interrupt after INIT | CPU 0 |
| [Late](results/late.json) | Hold CPU 1 before its claim until CPU 0 wins | CPU 0 |

The late case forces the ordering at the claim, without delaying the
physical delivery of the interrupt. CPU 1 records its failed attempt in
a second word and parks. CPU 0 requires this witness before printing
`fence-denied 1`. That extra wait is a test assertion specific to this case.

## Results

All three guests emitted one final CCM snapshot at step 4,003 and one
pass line with sum 500,500. CPU 1 finished the normal run. CPU 0 finished
both fault runs, with a denial witness in the late run. Replay rejected
101 changes across the three trials, including missing and duplicated
events, conflicting owner labels, changed sums and incorrect case selection.

## Reproduction

Replay from the repository root with Python 3.10 or later.

```sh
make check-fence
```

For fresh runs use the [sibling repositories](../docs/run.md), Linux
amd64, GCC with 32-bit code generation, GNU binutils and Go. Set QEMU,
KERNEL and BUSYBOX to absolute paths. These runs used QEMU 10.0.13 TCG,
Linux 6.12.117+deb13-cloud-amd64, static BusyBox 1.37 and Go 1.24.4.

```sh
out=$(mktemp -d)
for mode in normal missing late; do
    python3 -um fence.run "$mode" "$out/$mode.json" || exit 1
done
python3 -m fence.verify "$out"
```

The monitor-free runner records the two consoles through at least 150 ms
after the pass line. The verifier reconstructs the checkpoints from each
trial's nonce and program, checks the release seal and requires the exact
event sequence. Processor identities and the denial witness are guest
reports. The capture does not independently sample processor registers.
The test covers one CCM execution per boot. TCP, native resume, quorum
repair, RAM reclamation and physical hardware remain outside this test.
