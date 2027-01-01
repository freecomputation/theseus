# Experiment 33 · One trusted bit changes the handoff

Free Computation · 1 January 2027

[83-boot evidence](phase-results.txt) · [QEMU verification](https://github.com/freecomputation/theseus/actions/runs/53201791645) · [Mathematical proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/phase.md) · [Experiment 32](shield.md)

**Both kernels can correct one flipped bit and reject every two-bit error
in a six-byte handoff if they know who started and alternate strictly.**
Without this information the same guarantee takes at least 49 bits.
We implemented both versions. When we deliberately violated the starting
assumption, an undamaged message caused the computation to skip a generation.

## What the receiver already knows

Let A be zero and B be one. If a run starts with owner a, the receiver
after g completed requests is b = a XOR (g mod 2). Each transfer toggles
the owner. A receiver that knows a can therefore infer whether g is odd
or even. It cannot infer which of the 50 generations in its group is current.

The 779 reachable generation-cursor pairs from [the clean model](equivalence/Private.lean)
split into 388 odd and 391 even pairs. Each pair permits all 32-bit
streams. The [rank function](exchange/ready.rs) numbers the pairs in
the applicable group, appends the stream and rejects indices past the
end. Checks cover every prefix and a sample stream at each one.

| Fixed frame | Ready bits | Check bits | Overall parity | Total bits | Whole bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| [32, correct one](shield.md) | 42 | 6 | 0 | 48 | 6 |
| 33, correct one and detect two, unknown starting owner | 42 | 6 | 1 | 49 | 7 |
| 33, correct one and detect two, known alternating schedule | 41 | 6 | 1 | 48 | 6 |

To see optimality, a one-error correcting code needs a separate
radius-one ball for each report. In 46 bits even the smaller group
requires 47 × 388 × 2³² received words, more than 2⁴⁶. A shortened
Hamming code attains 47. To also reject every double error requires
distance at least four. Removing any one coordinate would give a
single-correcting code, so 48 bits are necessary. Appending overall
parity attains 48. Applying the same argument to all 779 prefixes
gives 49. The [proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/phase.md)
covers nonlinear codes too and specifies the role of trusted context.
This saving comes from a fact shared in advance. If the starting owner
must also travel through the faulty channel, this argument gives no saving.

## Implementation and independent checks

Both [generated modules](https://github.com/freecomputation/arbiter-synthesis/tree/8c4ad87b879a63746c5db422cd0a882da2588201/synthesis/generated)
place the check bits at powers of two and the overall parity at the last
active position. [extended.rs](exchange/extended.rs) requires the high
seven padding bits of byte seven to be zero. [phase.rs](exchange/phase.rs)
has no padding. The scheduler chooses the recipient. A build constant
records the starting kernel for the phase variant. The sender checks
the schedule against the current generation. The receiver uses only its
own identity and that constant to choose a group.

[Kernel](exchange/kernel.rs) · [Transfer and injection](exchange/shield.rs) ·
[Independent peer](exchange/verify.go) · [Generator verification](https://github.com/freecomputation/arbiter-synthesis/actions/runs/53201564499)

The fixed acknowledgement allows inspection before decoding. No rank,
fault position, request, checkpoint or generation travels through the
acknowledgement. The Go peer recomputes the complete physical image
using independent parity equations. It checks the erased old slot, zero
checkpoint area, inbox contents and IDE counters before recovery, then
checks the reconstructed task, mappings, report and disk. The ordinary
workload still writes and reads sectors. No I/O was needed for recovery.

## QEMU results

The [first 82 boots](https://github.com/freecomputation/theseus/actions/runs/53201694148)
and the [83-boot suite](https://github.com/freecomputation/theseus/actions/runs/53201791645)
agree on all 29 shared EXTENDED rows. The latter adds the wrong-start
control. It includes all 53 earlier boots. The table counts the 24 new
positive runs once. Each format ran both starting orders on reference,
stress and width-sweep inputs, clean and with a fault at every cut.

| Format | Clean transfers | Corrected transfers | Positions covered per repair run | Differences from steady reference |
| --- | ---: | ---: | ---: | ---: |
| 49 bits, wide / heal | 600 | 600 | 49 of 49 | 0 |
| 48 bits, phase / pair | 600 | 600 | 48 of 48 | 0 |

Every successful run matched all 101 reports and disk images. The Rust
host test paired every reachable prefix with every one- and two-bit
mask on one stream per prefix. That gives 37,392 single flips and
878,712 double flips for the phase format, and 38,171 and 916,104
respectively for the full format. The proof quantifies over all streams.
The [independent Python enumeration](https://github.com/freecomputation/arbiter-synthesis/blob/main/research/phase.py)
also tests both start orders and reversed phase. These finite checks
and the QEMU boots are separate evidence.

## Six controls

| Boot | Change at the first cut | Observed outcome |
| --- | --- | --- |
| wdouble, pdouble | Flip positions 1 and 2 | Both refused the frame that fooled Experiment 32 |
| wmixed, pmixed | Flip position 3 and overall parity | Both refused the frame |
| wpadding | Flip position 50, outside the 49 active bits | Refused noncanonical padding |
| shift | Switch to templates expecting the other starting owner | Wrong continuation accepted without a bit error |

All five refusals occurred before the next request, with QEMU exit 35.
In **shift**, A started with A-first configuration. We supplied unmodified
B-first builds as both subsequent templates. The first ready frame's
upper rank was zero. In the odd group that means generation 1 and cursor 1.
In the even group it means generation 2 and cursor 2. Its stream was
unchanged. The receiver reported no correction and proceeded.

| After the second actual request | Reference | Wrong start |
| --- | ---: | ---: |
| Generation | 2 | 3 |
| Instructions | 80 | 120 |
| Sum | 19,810 | 29,565 |
| Stream | 67e8760c | 67e8760d |
| Sector written | 1 | 2 |

The peer required this exact wrong state and its subsequent effects.
The erroneous run completed 99 handoffs and halted after 100 actual
requests with the same sum 500,500 and a different disk. The reference
takes 101 requests. Reversing the phase in the independent check accepts
776 of the 779 prefixes as a different legal triple. Three are refused.
The frame alone cannot identify a mistaken assumption shared outside it.

[Experiment 34](side.md) changes the transmitted checks to cover the
receiver’s local estimate. It reruns the wrong-start scenario at every
cut while retaining the six-byte width.

## Reproduction and limits

Use the [disposable QEMU setup](exchange/#reproduction) and run
`make check-exchange` from the root. The [workflow](.github/workflows/theseus-exchange.yml)
pins the generator revision and compares all recorded outcome rows.
The frame occupies six or seven bytes inside a reserved 4 KiB inbox.
Code, disk, VM, drivers and the controlling jump remain available.
The tests use a single virtual CPU with completed I/O and deterministic
software fault injection. The guarantee excludes a damaged decoder, repeated or skipped
transfers, arbitrary host kernels, physical memory faults and crashes. Three or more flipped bits can evade these checks.
