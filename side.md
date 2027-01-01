# Experiment 34 · Correcting the receiver’s assumption

Free Computation · 1 January 2027

[104-boot record](side-results.txt) · [QEMU run](https://github.com/freecomputation/theseus/actions/runs/53202920263) · [Proof and bounds](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/side-bit.md) · [Previous failure](phase.md#six-controls)

In Experiment 33 a bad starting-owner setting caused the receiver to
accept an intact six-byte message as generation 2 instead of generation 1.
The computation finished one request early. **This time both kernels
were configured with the wrong starting owner throughout six runs. They
recovered the correct generation at all 600 switches.** The new format
still transmits exactly six bytes.

[Experiment 35](split.md) changes the decoder so a bad estimate and a
damaged frame bit can be corrected together. It also tests what happens
when the receiver has to reject two damaged message bits.

## What changed

The receiver sees a frame and has a local estimate of whether the current
generation is odd. Under strict alternation it can estimate this bit by
comparing its identity with the configured starting kernel. A mistaken
configuration reverses the estimate. The sender already knows its
committed generation and does not need this setting to encode the report.

Previously, the receiver used the estimate to choose the table **after**
checking the frame. This meant a correct frame could select the wrong
table. Now the sender includes the true odd/even bit in the parity checks
but omits the bit itself from the frame. The receiver inserts its estimate,
checks the resulting word and uses the **corrected** bit to choose a table.

| Ready report (generation, cursor, stream) | Earlier bytes | New bytes |
| --- | --- | --- |
| (2, 2, 0) | `00 00 00 00 00 00` | `00 00 00 00 00 00` |
| (1, 1, 0) | `00 00 00 00 00 00` | `00 80 00 80 00 80` |

The two transmitted words differ at positions 16, 32 and 48. The
expected local bits also differ, giving four differences in all.
The code can correct a mistaken estimate or one damaged frame bit.
If both occur together it must reject. This changes the encoding and
the decoder together. The earlier frames are not interchangeable with
this format.

## The mathematical contract

The preceding phase ranks count 388 odd and 391 even generation-cursor
pairs, each with 2³² possible stream words. Within each group the rank
fits in 41 bits. Append the true phase as the most significant data bit.
The [generated encoder](exchange/side.rs) applies the
[49-bit extended code](exchange/extended.rs). In the full code, the
phase occupies position 48 and overall parity occupies position 49.
Only positions 1 through 47 and 49 are stored in the inbox.

The observer and Rust interface number **transmitted** bits from 1 to
48. A reported correction of 48 repairs overall parity. Index 49 means
the decoder repaired the local estimate. Zero means clean.
The Python model uses the original positions of the full codeword.

Any two different reports must differ in at least four places across
the frame and the receiver's expected local bit. For reports with the
same phase the frame itself must supply all four differences. For
opposite phases it must supply at least three. The code above attains
both separations. If a frame with 47 or fewer transmitted bits sufficed,
adding the local bit would give at most 48 total bits for all 779 × 2³²
reports with distance four. Removing one bit leaves distance at least
three, contradicting the [47-bit packing bound](shield.md#minimum-length).
This establishes the minimum for this joint error model. The
[general distance condition](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/side-bit.md#a-distance-test-for-other-handoff-contracts)
covers other deterministic observations and fault budgets.

## Running kernels

[Rank and inverse](exchange/ready.rs) · [Mailbox](exchange/shield.rs) ·
[Go observer](exchange/verify.go) · [Build profiles](exchange/run.sh)

The 104 boots include the previous 83. Each of the following three sets
adds six boots covering both starting orders and the reference, stress
and width-sweep inputs. The sender writes the physical bytes in the
successor inbox. The receiver installs its own mappings and clears the
old slot. A separate observer recomputes the frame and supplied hint,
checks the guest bytes and waits for the reported correction. The same
serial acknowledgement releases each inspection.

| New boots | Transfers | Frame repairs | Hint repairs | Report or disk differences |
| --- | ---: | ---: | ---: | ---: |
| side, clean | 600 | 0 | 0 | 0 |
| fix, one injected frame flip at each cut | 600 | 600 | 0 | 0 |
| skew, wrong starting owner at every cut | 600 | 0 | 600 | 0 |

Each repair run in the second row traversed all 48 transmitted positions.
In the third row the kernels retained the wrong build setting. Each
receiver corrected its estimate afresh. No repair rewrote the setting.
Each successful boot matched the uninterrupted model on all 101 reports
and 101 disk images. The IDE counters did not advance during recovery.
The workload still used the disk for its ordinary requests.

| Rejection control | Faults at first transfer | Syndrome | Outcome |
| --- | --- | ---: | --- |
| sdouble | Frame positions 1 and 2 | 3 | Refused |
| joint | Wrong hint and frame position 3 | 51 | Refused |
| jointpar | Wrong hint and overall parity | 48 | Refused |

Each control exited with status 35 before a second request. The receiver
does not silently continue when the single correction budget is exceeded
by these pairs. Three changes can defeat this guarantee. In the example
above, flipping all three differing physical positions makes the first
frame look like the second with a faulty hint. The host tests exercise
that exact failure.

## Reproduction and boundaries

Run `make check-exchange` from the repository root with the
[disposable VM configuration](exchange/#reproduction). The
[workflow](.github/workflows/theseus-exchange.yml) compares the module
with the pinned generator output. The [separate generator run](https://github.com/freecomputation/arbiter-synthesis/actions/runs/53202890137)
checks all single and double masks on 256 payload samples. The
[Python model](https://github.com/freecomputation/arbiter-synthesis/blob/main/research/side_bit.py)
and the Rust host tests cover one stream per reachable prefix, including
38,171 single changes and 916,104 pairs. These enumerations do not
represent additional QEMU transfers.

Six bytes describe the physical message inside a reserved inbox page.
The receiver supplies one further, fallible bit. The model assumes one
CPU, a complete handoff, an accurate sender generation, an intact decoder,
strictly alternating owners and completed device operations. It does not
restore a lost disk, arbitrate simultaneous writers or validate physical
hardware. A wrong estimate consumes the entire correction allowance for
that cut.
