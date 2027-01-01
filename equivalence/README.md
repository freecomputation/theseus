# Milestone 24 — Observable equivalence across replacement

**Result.** The two-task machine below has the same sequence of logical reports
and disk images with any finite pattern of successful boundary transfers as
with one uninterrupted owner. Under a private handoff contract its live
pre-dispatch reports require **35 bits** when the receiving owner knows the
generation and it lies in 7 through 100. They require **42 bits** when the
receiver must determine the generation as well, across cuts 1 through 100.

The statements quantify over all allowed input streams. The bounds measure
how many fixed-width messages a receiver must be able to distinguish. They
exclude fixed code, a retained disk, packet metadata, integrity checks and
alignment. They do not measure the footprint of a kernel or a complete
transport.

## What an observer can see

Start with nine zero words, raw device state zero and eight sectors initially
filled with `0xa5`. A round at generation `g` is allowed for `0 ≤ g ≤ 100`.
Its input is a 32-bit word `x` and an independent command bit `b`.

1. Before the request or any disk read, report `(g, w, c)`, the generation,
   rolling word and logical cursor. The initial generation is a public
   constant. Each subsequent generation also appears in the preceding
   committed body.
2. Execute two tasks in either order. The [CCM sum](../repeat/guest.rs)
   advances by 40 instructions for generations 0 through 99 and by three
   instructions at generation 100. The rolling task computes
   `rotl32(w, 5) XOR ((x + g) mod 2^32)`. Both use the same old generation.
   Increment the generation once after both finish.
3. The device state is `2c + last`, with `c` in 0 through 7. Starting at
   `c`, write and read back `1+b` consecutive sectors circularly. The
   next state is `2*((c+1+b) mod 8) + b`. Each 512-byte sector at logical
   index `j` corresponds to LBA `8+j`. For the resulting body `s`,
   define `seed = s[0]*0x01010101 XOR s[6] XOR s[8] XOR x XOR j*0x9e3779b9`.
   Store word `i` as `rotl32(seed, i mod 32) XOR i` in little endian, with
   32-bit wrapping arithmetic.
4. Observe the full resulting body, next cursor and disk contents. This
   determines each written sector and successful readback for the common
   request. Retain the final logical state even for a script with no rounds.

The body is `[generation, steps, pc, halted, r0, r1, r2, r3, rolling]`.
A successful handoff can copy all nine little-endian words and keep just
`c` for the device, restoring raw state `2c`. The
[generated rotor](https://github.com/freecomputation/arbiter-synthesis/blob/55ed089ae5e355500ab63d15d388deb941d30f1c/synthesis/generated/rotor.rs)
implements this cursor quotient. The host checker uses an independent
arithmetic implementation.

## Equivalence proof

[Simulation.lean](Simulation.lean) projects away the owner, task order and
previous command bit. It compares a switching implementation with a fixed
order, logical-cursor reference. Both use the same deterministic task
functions and disk update. Each task writes a disjoint component. Doing
them in either order gives the identical body, including the old generation
seen by both. Packing and dividing by two preserves the cursor for either
command. These facts give the one-round simulation.

Induct on a list of requests, successful transfers and precommit rejections.
Erasing a transfer preserves the projection, including the disk. Erasing a
rejection is valid only when the failed candidate has made no visible
change. A request gives the same pre-dispatch report and the same post-state
on both sides, then induction applies to the rest. This proves equality of
the whole trace and final state. It permits multiple transfers at a cut,
including the one immediately before generation 100. Two switching runs
with the same erased requests therefore agree by transitivity.

The induction is parametric in the task and disk functions. For the Rust
fixture restrict it to the 101 valid rounds from reset. It gives a safety
property for every finite prefix, with no guarantee that an owner will
eventually complete a round.

At reset the CCM state is a known constant. At every later generation its
value is a deterministic function of the generation alone. The Lean invariant
`consistent` records this fact. The theorem `replay_equivalence` permits
each replacement independently to copy the full body or to rebuild the
task using just the generation and the reset program. The retained disk is
still required. Reconstruction may use different amounts of time and work.

## Exact private transfer capacity

For this question the decoder must issue the ready report before receiving
another request or reading any retained disk, packet, old log, clock, owner
identity or other source of history. It may have the fixed program and the
stated public parameters. All history-dependent information available
before the report counts towards the private message. A deterministic
decoder given one code can produce only one such report.

[Private.lean](Private.lean) proves the following steps.

1. **Reachability.** After `g` requests with `k` two-sector commands,
   `c = (g+k) mod 8`. Every count from 0 through `g` is possible. Once
   `g ≥ 1`, the last input can force any target word `u` independently
   of the commands. If the previous word was `v`, choose the final input
   `(u XOR rotl32(v,5)) − (g−1)` modulo 2³². The lemma `steer` proves
   this operation for the explicit 32-bit rotation, XOR and modular sum.
2. **Known generation.** Exactly `min(g+1,8)` cursor values are reachable.
   For each fixed `7 ≤ g ≤ 100`, there are 2³² × 8 = **34,359,738,368**
   possible pre-dispatch pairs. Any collision loses an immediately observable
   distinction. The map `8*w+c` reaches the lower bound. For smaller
   positive `g`, use the cursor's rank among the reachable values.
3. **Generation also private.** At cuts 1 through 6 the numbers of cursor
   values are 2, 3, 4, 5, 6 and 7. At cuts 7 through 100 there are eight
   each. Because `g` is observed, we must add the disjoint possibilities.
   The count is `(27 + 94*8)*2^32 = 3,345,779,523,584`. This exceeds
   2⁴¹ and fits in 2⁴². The proof `dense_lower` even allows the encoder
   to use additional history when choosing its message.
4. **No gaps.** Let `a(g)` be the sum of the counts for earlier generations
   beginning at 1. Compute `k = (c + 8 − g mod 8) mod 8`. The dense code
   `(a(g)+k)*2^32 + w` fills the integers from zero through
   3,345,779,523,583. High digits identify one of 779 consecutive slots.
   The slot determines `g` and `k`, hence the cursor. The lower 32 bits
   give the stream word. The theorem `dense_upper` proves the inverse on
   every reachable report. A simpler seven-bit generation, 32-bit word and
   three-bit cursor also meet the 42-bit width while leaving unused patterns.

The theorem `capacity` combines these facts for the specified rolling
task. A decoder covering all reachable ready reports exists with `n`
messages **if and only if** `n ≥ 3,345,779,523,584`. The corollary
`fixed_width` checks the 41-bit impossibility and 42-bit sufficiency.

The three-bit device quotient, 35-bit pair and 42-bit report answer different
questions. For example, a receiver that already knows the generation from a
counter is outside the 42-bit lower bound. An experiment limited to one
scripted input sequence can populate only a fraction of the message space.
The bounds apply to an implementation required to handle all valid inputs.

## Evidence and reproduction

Run from the repository root with `rustc`, `rustfmt` and Lean 4.8.0.

```sh
sh equivalence/check.sh
```

The [workflow](../.github/workflows/theseus-equivalence.yml) checks the
Lean archive checksum, compiles both Rust builds with overflow checks and
warnings as errors, compares their stdout against [results.txt](results.txt)
and checks both Lean files. No external crates or Lean packages are required.
The [archived output](run.txt) of the
[verified run](https://github.com/freecomputation/theseus/actions/runs/53109850196) records tool versions, both result sets and the
axiom reports.

| Check | Result | Scope |
|---|---:|---|
| Reachable control states | 3,136 | Exact closure on generation, reference cursor, physical raw state and scheduling order |
| Transfer edges | 6,272 | Both possible next orders, including repeated transfers |
| Request edges | 6,208 | Both command values at every live control state |
| Dispatch comparisons | 111,744 | Six prior words × six inputs per live state |
| Single-bit omissions | 3,290 | 35 witnesses per cut from 7 through 100 |
| Dense transfer paths | 4,674 | Six word values at each of 779 slots |
| Complete host traces | 16 | 1,204 transfers, 1,616 prefixes and 2,424 sector readbacks |

[check.rs](check.rs) evaluates [model.rs](model.rs) against a closed-form
instruction-count oracle, a doubled-word rotation and a byte-at-a-time disk
oracle. The final CCM state is `[4003, 6, 1, 0, 1, 500500, 207088]`.
The trace fixtures include no transfers, 100 successive transfers and
multiple changes before a single round. Negative controls reject invalid
lengths and cursor tags. Resetting the cursor, dropping a stream word,
dispatching twice or corrupting a readback changes an observation. Exposing
the last-command bit also distinguishes an otherwise safe transfer.

## Scope

The finite traversal is exhaustive on the stated control projection.
The Rust data tests sample words and sector contents. Lean covers every
request sequence in the abstract transition system and proves the counting
theorems. The correspondence with compiled Rust, the hardware owner gate
and effective I/O requires separate implementation evidence.

A bounded TCP experiment can compare reconstructed application reports
provided that the transport preserves order, content and exactly-once
delivery to that observer. Sequence numbers, pending bytes and acknowledgments
must be dealt with separately. The private-message counts omit this state.
Timing, kernel identity, intermediate writes, partial I/O failures, arbitrary
machine code and a general TCP stack are outside the equivalence claim.
