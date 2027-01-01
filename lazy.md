# Experiment 36 · When must the receiver read the last bit?

Free Computation · 1 January 2027

[Interactive example](https://freecomputation.org/last-bit.html) · [Proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/lazy.md) · [158-boot log](lazy-results.txt) · [QEMU run](https://github.com/freecomputation/theseus/actions/runs/53210280072)

The receiver can skip the seventh byte whenever the first six bytes
identify a legal report exactly. It can also skip the seventh byte if
the first six are beyond repair. **Only a tentative single-bit repair
forces the last read.** This is exact for the fixed order in which the
receiver sees the first 48 bits before deciding whether to read bit 49.

[Experiment 35](split.md) established a minimum of 49 transmitted bits
to recover from one message error and refuse two when the receiver
can be mistaken about which kernel started. We keep that entire
message. We change which bytes the receiver loads and what it reports
about faults. The required outputs are the continuation or a refusal,
and on success whether the local generation estimate was wrong.
Locating a flipped bit in an unread byte is outside this contract.

## Why the read is conditional

Any two legal full messages differ in at least four positions. Their
six-byte prefixes therefore differ in at least three. This leaves at
most one legal prefix within one flip of the observed bytes.

| Six-byte result | Action | Guarantee |
| --- | --- | --- |
| Exact legal report | Resume without byte seven | Both possible last bits are within one change of this report |
| One repair gives a legal report | Load byte seven and check all 49 bits | One completion requires recovery, the other requires refusal |
| No legal report within one change | Refuse without byte seven | Neither completion can require recovery |

For the middle row, start with a legal word. Flip position 3. Then
compare that reception with positions 3 and 49 both flipped. The first
48 bits and the receiver's estimate are the same in both cases.
A decoder that skipped the last bit would give the same answer where
opposite answers are mandatory. This argument works for any prefix
position, even when a rank check rules out all other histories.

The decision is pointwise optimal after the fixed prefix. It does not
settle the minimum among arbitrary orders of individual bit probes.
The [independent model](https://github.com/freecomputation/arbiter-synthesis/blob/main/research/lazy.py)
tests both estimates and all masks through weight two at 779 sampled
reports. For each estimate it skips 779 of 779 clean reads, 779 of
38,171 single-fault reads and 307,608 of 916,104 double-fault reads.
The last group already fails the short decoder. See the
[enumeration](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/lazy.txt).

## Running code

The [mailbox receiver](exchange/shield.rs) reads six bytes using
volatile loads and invokes the [short decoder](exchange/ready.rs).
It ignores the estimate-mismatch flag when testing for a tentative
repair. If a repair is possible, it reads the seventh byte once and
runs the long decoder on the saved prefix and the new byte.

The serial line named `extra` reports whether that conditional volatile
load executed. The [observer](exchange/verify.go) checks the decision
at each cut against the injected error and expected state. It also
checks the physical mailbox before recovery and verifies the successor's
state, the cleared former slot, the task reports, disk contents and
I/O counters. Its inspection of guest RAM is separate from the kernel
loads. The observer sends no bit location to the receiver.

## Measurements

The 158 boots include all 144 previous cases. Each positive row below
contains six new boots covering both starting orders and three workloads.
Both kernels were configured with the wrong starting identity throughout.

| Trial | Handoffs | Seventh-byte loads | Skipped | Prefix repairs |
| --- | ---: | ---: | ---: | ---: |
| Intact message | 600 | 0 | 600 | 0 |
| One active bit flipped on every handoff | 600 | 588 | 12 | 588 |

The fault cycles through positions 1–49 twice and then 1–2 in each run.
The 12 skipped loads in the second row are faults confined to bit 49.
The six-byte prefix already determines the right result. Both groups
match the uninterrupted workload on all 101 reports and disk images
per boot. No recovery read from the disk was performed.

The two additional controls modified the first transfer. Both required
the last read and exited with status 35 before the next request.

* Positions 16 and 32 reproduce the ambiguous prefix of the
  [earlier collision](split.md#a-wrong-continuation-in-six-bytes).
* Positions 3 and 49 test a damaged prefix and damaged final bit.

For these workloads the receiver issued 7,788 mailbox byte loads
instead of the 8,400 needed to load every byte at every positive cut.
The sender still wrote 8,400 bytes. The six-byte trial decode adds
work, especially when the receiver must run the long decoder too.
This experiment measures explicit loads. It does not measure cache
lines, wall time, energy, or a reduction in stored state.

## Reproduction and limits

Run `make check-exchange` using the [disposable VM setup](exchange/#reproduction).
The [runner](exchange/run.sh) builds separate images for the conditional
receiver. The [workflow](.github/workflows/theseus-exchange.yml) runs
the full suite. Rows starting with `LAZY` identify the new cases.
The `extra_reads` field counts only the final mailbox byte.

The model assumes one virtual CPU, completed device operations, strict
alternation, a correct sender and decoder, and a complete, stable message.
The seven unused bits of the seventh byte are outside the fault model.
Skipped reads cannot check that padding. Use the Experiment 35 full
decoder if padding checks or detection of every single fault are required.
The guarantee does not cover three active flips, arbitrary crashes or
physical hardware behavior.
