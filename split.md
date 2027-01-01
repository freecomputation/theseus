# Experiment 35 · When both the receiver and its message are wrong

Free Computation · 1 January 2027

[144-boot record](split-results.txt) · [Run in QEMU](https://github.com/freecomputation/theseus/actions/runs/53205492093) · [Proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/split.md) · [Research supplement, pages 5–6](paper/handoffs.pdf)

In [Experiment 34](side.md) the successor stopped when the starting
kernel was misconfigured and the message had a flipped bit. Here we
require it to continue correctly in that case. **The sender can use
the same six bytes.** If the receiver must also reject every two-bit
message error, the minimum rises to 49 transmitted bits.

Both versions recovered 600 handoffs apiece in which **every** message
had a flipped bit and **every** receiving kernel had the wrong starting
identity configured. Each version matched the uninterrupted calculation
at every reported step, including the evolving disk image.

## Which guarantee does a bit buy?

A handoff must identify the generation, cursor and 32-bit stream before
another request. We call the generation's odd or even value its phase.
Because kernels A and B alternate strictly, comparing the receiving
kernel with the configured starter gives a local phase estimate. A wrong
starting identity reverses that estimate.

| Protocol | Wrong estimate alone | One frame flip and wrong estimate | Two frame flips and correct estimate |
| --- | --- | --- | --- |
| [34, shared limit](side.md), 48 bits | Recover | Reject | Reject |
| 35, 48 bits | Recover | Recover | Can accept the wrong report |
| 35, 49 bits | Recover | Recover | Reject |

The 49-bit version rejects any pair of active frame flips even with a
wrong estimate. No decoder in the table promises rejection of all triples.
These are alternative protocols chosen before the run. A receiver cannot
learn which guarantee was intended by inspecting the six bytes.

If the estimate can fail independently, either estimate is consistent
with every report. It cannot separate any two reports. The frame must
supply all the distance required to distinguish the 779 × 2³² reports.
The [proof and matching construction](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/split.md#tight-bounds-for-the-kernels)
give the exact 48- and 49-bit minima for fixed binary frames. The
[general criterion](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/split.md#distance-criterion-for-separate-fault-budgets)
also covers multiple locally observed bits and other error limits.

## A wrong continuation in six bytes

Take the [first reference request](exchange/results.csv). Its stream is
`e2786274`. Generation 1 with cursor 1 and generation 2 with cursor 2
both have prefix zero in their phase tables. Compare two possible
histories using that stream. Positions start at one, low bit first.

| Generation and cursor | Sent bytes | Flips | Received bytes | Estimate |
| --- | --- | --- | --- | --- |
| 1 and 1 | `a3 27 0c 4f 38 80` | 16, 32 | `a3 a7 0c cf 38 80` | Odd, correct |
| 2 and 2 | `a3 a7 0c cf 38 00` | 48 | `a3 a7 0c cf 38 80` | Odd, wrong |

The required correction of the second history forces the receiver to
choose generation 2 for the first as well. The first history was the
live `collision` control. The other row is its mathematical witness.

The successor flipped position 48, reported a disagreement with its
correct estimate, and advanced one generation early. After the second
request it reported **29,565** where the uninterrupted run gave
**19,810**. It reached 500,500 in 100 requests instead of 101. The
observer compared the entire trace against the [wrong-start run](phase.md#six-controls)
from Experiment 33. Every row matched that earlier failure. The initial
faults were different, yet the ensuing computations were identical under
this workload.

## What ran

The [generated Rust module](exchange/split.rs) tries both possible
completions of the omitted bit in the six-byte frame. It keeps only a
completion with its phase unchanged and at most one corrected frame
position. The longer encoder appends the true phase as physical bit
49, reversing the omission. Bits 50–56 are zero padding. Both decoders
compare the recovered phase with the estimate. The [rank decoder](exchange/ready.rs)
uses the recovered phase to select the generation and cursor. No setting is rewritten.

The [sender](exchange/shield.rs) writes the bytes and flips the specified
physical positions. The receiver clears the old 512 KiB slot. Before
decoding, a [separate Go observer](exchange/verify.go) checks the actual
inbox, the empty prior state, the cleared slot and the disk. It independently
computes the syndrome from the wire bits. A constant acknowledgement
releases the inspection. The receiver gets no fault location from the host.
Recovery uses no disk read or earlier checkpoint.

The low seven bits of the returned status give the corrected physical
position, or zero for no frame correction. Bit 7 reports disagreement
with the local estimate. In the log, `hint_corrected` counts these
disagreements. A mismatch alone cannot establish which source was wrong.
In `collision`, status 176 at the first cut means position 48 and a
disagreement. The next 98 switches reported disagreement without a frame
correction.

## QEMU record

The 144 boots retain all 104 earlier cases. Each row below accounts
for six additional boots across both orders and three workloads
(reference, stress and width sweep). Each row matched all 101 reports
and disk images per boot. Each single-fault run covered every active
frame position at least twice in its 100 handoffs.

| Build family | Bits | Handoffs | Frame repairs | Estimate mismatches | Both at once |
| --- | ---: | ---: | ---: | ---: | ---: |
| bare | 48 | 600 | 0 | 0 | 0 |
| blind | 48 | 600 | 600 | 600 | 600 |
| guard | 49 | 600 | 0 | 0 | 0 |
| guardfix | 49 | 600 | 600 | 0 | 0 |
| guardbad | 49 | 600 | 0 | 600 | 0 |
| guardboth | 49 | 600 | 600 | 600 | 600 |
| Total | | 3,600 | 1,800 | 1,800 | 1,200 |

The final column is a subset of both preceding columns. Four control
boots are excluded from these totals.

| Control | Frame change at first cut | Starting estimate | Observed result |
| --- | --- | --- | --- |
| guarddouble | Positions 16 and 32 | Wrong | Rejected before request 2 |
| guardmixed | Positions 3 and 49 | Wrong | Rejected before request 2 |
| guardpad | Padding position 50 | Wrong | Rejected before request 2 |
| collision | Positions 16 and 32 | Correct | Accepted the wrong generation |

## Replaying the failure without QEMU

From the repository root, run `python3 paper/replay.py` with Python 3.10
or later. The [standalone replay](paper/replay.py) uses integer arithmetic
and a byte array to reconstruct the workload. It verifies the 101 reference
reports and both final disk digests. It also checks that the three
refusals left the disk exactly as it was after the first request.

Use `python3 paper/replay.py --trace` to print the predicted 100-request
collision trace. The archive records the first differing report, counts
and final disk digest for this control. The CSV is a reconstruction.
The Go observer compares every report of the two wrong runs in QEMU.

## Reproduction and scope

Use [the disposable VM setup](exchange/#reproduction) and run
`make check-exchange` at the repository root. The [workflow](.github/workflows/theseus-exchange.yml)
compares the codec with pinned generator output, runs the Rust host
tests, boots the separate kernel builds and compares the observations
with the archived records. Build hashes may vary across toolchains.

The [independent Python checker](https://github.com/freecomputation/arbiter-synthesis/blob/main/research/split.py)
tests both possible estimates, one stream per reachable prefix and
all single and double masks. For each estimate the six-byte decoder
accepted 571,104 of 878,712 pairs incorrectly. Every such error changed
phase. The seven-byte decoder rejected all 916,104 pairs. These are
[enumerated cases](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/split.txt),
separate from the live trials. They do not measure a physical error rate.

The byte counts refer to the message inside a reserved 4 KiB page.
The experiment assumes a correct sender, a complete frame, a working
decoder, known message format, one virtual CPU, strict alternation and
completed device operations. The tests use software fault injection
in QEMU. They make no claim about hardware validation, incomplete writes,
concurrent ownership or recovery from a faulty sender.
