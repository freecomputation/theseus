# Experiment 32 · Correcting a live handoff in six bytes

Free Computation · 1 January 2027

[53-boot record](shield-results.txt) · [QEMU run](https://github.com/freecomputation/theseus/actions/runs/53201297161) · [Proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/protected.md) · [Next experiment](phase.md)

**Two running kernels exchanged 600 clean frames and 600 frames with
one flipped bit each. Every valid run matched its uninterrupted reference.**
The receiver needed six bytes, with no previous checkpoint, request
history or recovery read. All 48 positions were exercised in each of
the six runs with faults. A separate two-error control still reached
500,500 after losing continuity.

## What exactly is in the six bytes?

A successor must report generation, stream word and logical disk cursor
before accepting the next request. This returns to the private contract
of [Experiment 27](exchange/). It does not ask for the last request
itself. The old disk contents stay on disk. Both starting orders are
possible and the decoder has no hint about the generation. The task
and its arithmetic table are fixed program text.

| Design | Data carried at the cut | Other evidence used for recovery |
| --- | --- | --- |
| [27, compact](exchange/) | 16 bytes including check word, tag and padding | None |
| [31, reusable residual](ring.md) | 4 residual bytes plus 8 checkpoint bytes | One 512-byte read of the completed write |
| 32, single correction | 6 bytes including all six check bits | None |

These sizes count the handoff representation. The guest still reserves a
4 KiB inbox page and two 512 KiB kernel slots. The full memory footprint
has not shrunk to six bytes. Single-CPU control passes by a jump only
after the sender finishes the writes. There is no concurrent reader or
separate tag. An all-zero frame can be valid. The jump and frame boundary
are trusted, and a crash during publication is outside the model.

## Minimum length

At generation $g$ the cursor has $m_g=\min(g+1,8)$ possible values.
The final request can force any of the $2^{32}$ stream words independently.
All ready reports differ observably. The [Lean development](equivalence/Private.lean)
establishes the clean count $M=779\cdot 2^{32}$ and the 42-bit minimum.
The arithmetic state follows from the generation. The previous raw
driver command is immaterial to future transitions.

The [ranker](exchange/ready.rs) numbers the reachable generation-cursor
pairs consecutively, adds the stream as the low 32 bits and refuses an
unreachable pair. On receipt it validates the decoded rank before using
it. An unused rank cannot represent a legal ready report.

For one unknown bit error, every transmitted word needs a disjoint set of
possible received words consisting of itself and each one-bit neighbor.
At 47 bits the demand is $48M=160{,}597{,}417{,}132{,}032$, exceeding
$2^{47}=140{,}737{,}488{,}355{,}328$. A shorter solution could be padded to
47, so those are excluded as well. A shortened Hamming code puts the 42
rank bits into the non-power-of-two positions of a 48-bit frame. Six
checks make the XOR of all occupied positions zero. One error makes
that XOR equal to exactly the damaged position, numbered from one.
The [construction, proof and mask counts](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/protected.md)
apply classical coding theory to this specific state space. The code
is optimal even among nonlinear fixed-width schemes for this contract.

## What the observer saw

[Sender and receiver](exchange/shield.rs) · [Generated code](exchange/protected.rs) ·
[Independent Go observer](exchange/verify.go) · [Kernel](exchange/kernel.rs)

The sender writes the actual six bytes and the fault build toggles one
of them in memory. At cut $g$ the bit position is $1+((g-1)\bmod 48)$.
The successor installs its memory mappings and clears the entire prior
slot before reading the frame. It emits `sealed` and waits. The peer
samples physical memory through QMP, checks every frame bit with a
separately implemented parity calculation and verifies that the other
4,090 inbox bytes, former slot and old checkpoint area are zero. It sends
the same acknowledgement each time. Neither the mask nor a length is
supplied. The successor decodes, reconstructs both tasks and clears the
inbox. The peer checks the reported correction, ready fields, registers,
mappings, complete disk image and I/O deltas. Reads and writes for the
workload still occur. Between inspection of the frame and the next ready
report the IDE counters did not advance.

Each row covers both starting orders, once clean and once with injections.
Each boot had 100 handoffs and 101 committed reports including the halt.
The final disk digests and command counts are in the [run log](shield-results.txt).

| Workload | Clean handoffs | One-bit repairs | Report differences | Disk differences |
| --- | ---: | ---: | ---: | ---: |
| Reference | 200 | 200 | 0 | 0 |
| Stress | 200 | 200 | 0 | 0 |
| Width sweep | 200 | 200 | 0 | 0 |

## Failure controls

* **hole** sends a correctly protected rank with upper index 779.
  Only indices 0 through 778 exist. The receiver refused it before
  accepting a second request, with QEMU exit status 35.
* **far** flips positions 16 and 33. Their XOR is 49, outside the frame.
  This receiver also refused the frame with status 35.
* **alias** flips positions 1 and 2. The decoder concludes position 3 is
  wrong and toggles an intact stream bit. The first disk write and done
  report match the reference. The next ready stream is `e2786275`
  instead of `e2786274`. All 100 subsequent done reports differ. The
  arithmetic sum still reaches 500,500 and the VM exits normally. The
  final disk digest differs. The peer required the exact wrong history.

The last case demonstrates why a correction report is insufficient
evidence of success outside the assumed fault model. For the 779 rank
prefixes paired with all 1,128 two-bit masks, 198,645 cases fail the
syndrome test, 24,711 fail rank validation and 655,356 silently produce
a different valid triple. This partition covers every stream by linearity
of the error difference. The counts describe an enumeration, not
probabilities for a physical device.

## Verification record

Run `make check-exchange` from the root with the [disposable QEMU setup](exchange/#reproduction).
The suite retains all earlier cases. The [first build](https://github.com/freecomputation/theseus/actions/runs/53201133956)
required an unavailable C comparison routine. The [successful revision](https://github.com/freecomputation/theseus/commit/202788ce09cbce23e3f58ba6e9eb3d99c218a132)
checks each reconstructed word against the volatile task page.
The Rust host tests check every reachable prefix with four stream
patterns and 48 single flips, giving 149,568 correction trials. They also
classify 878,712 prefix and double-mask cases. The separate
[generator tests](https://github.com/freecomputation/arbiter-synthesis/actions/runs/53201008890)
exercise widths 1 through 57. The 53 boots include the 38 earlier boots,
12 valid new runs and three controls. Later versions of the suite compare
the SHIELD rows with this archive.

The faults are deterministic test writes to guest memory. No physical
memory errors, simultaneous owners, damaged instructions, replay,
adversarial changes or arbitrary operating systems are covered.
