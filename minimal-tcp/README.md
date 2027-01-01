# Experiment 23 · How much TCP state must cross a kernel handoff?

Free Computation · 1 January 2027

A kernel sends a report and hands over control before reading the ACK.
Once its successor erases the old image, the sender can no longer
retransmit. The new kernel still owes the peer those bytes.
The [capstone](../capstone/) already holds the receipt used to make
the report. The successor can regenerate the entire **69-byte**
segment payload from that receipt, the generation and the known role.
The next request has a different fate. A receiver that has already
acknowledged its bytes cannot count on the peer to send them again.

For the [bounded interface below](#what-is-minimized), **22 bytes**
are necessary and sufficient for the TCP continuation. The complete
control record including application state, interrupted registers,
diagnostics and integrity data fits in **338 bytes**, down from 460
(26.5% smaller). The 338-byte size is a demonstrated upper bound.
We ran the compact format between live kernels and tested every byte
of the reconstruction.

[Rust codec](codec.rs) · [Proof](#theorem) · [Packet trace](results/live/observer.json) ·
[Live run](https://github.com/freecomputation/theseus/actions/runs/53109178611) ·
[Replication](https://github.com/freecomputation/theseus/actions/runs/53109384042) ·
[General retention criterion](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/retention.md)

## Measurements

The first three rows are historical 460-byte transfers replayed offline.
The last two used 338-byte transfers between kernels in one VM with
a separate Linux peer. Each row contains 100 handoffs and 101 reports on a single connection.
Both codecs reproduced every one of the 460 bytes in each archived
state, including diagnostic fields, padding and the original seal.

| Capture | Peer port | Client SYN sequence (hex) | Server / client repeats | Exact at each width |
| --- | ---: | --- | ---: | ---: |
| [Capstone first](../capstone/results/) | 48311 | c9a355ec | 5 / 3 | 100 |
| [Capstone repeat](../capstone/repeat/) | 39679 | d13e757a | 5 / 3 | 100 |
| [Capstone partial output](../capstone/payload/) | 43461 | 7f6dc1c6 | 7 / 4 | 100 |
| [Compact](results/live/) | 40799 | 6df75700 | 5 / 3 | 100 |
| [Compact partial output](results/payload/) | 34027 | c659e985 | 5 / 3 | 100 |

In the first compact run the [Linux peer](results/live/peer.log)
saw one SYN, one SYN-ACK, no FIN or reset and 101 ordered reports.
The [host](results/live/host.log) switched 100 times with three
pre-commit rollbacks and 39 distinct interrupted program counters.
Generations 1, 2 and 3 retried after an invalid instruction, a timer
deadline and an outer mailbox checksum mismatch respectively.
The [physical snapshots](results/live/native.json) record zero
compressed output bytes at switch 100. The native program finished
in the final generation, matching all 131,118 output bytes from Linux.
We therefore ran a [separate partial-output trial](https://github.com/freecomputation/theseus/actions/runs/53109611371)
arming the timer only after at least 16 KiB had been written. The
monitor compared the same 16,386-byte prefix at all 100 stops and
verified the full 131,118 bytes at exit. The [saved frames](results/payload/native.json)
show 20 distinct instruction addresses. All 100 snapshots fall
between writes. This run establishes preservation of a partial
output across switches. The observed output length stayed constant.

Five server reports were deliberately lost. Each replacement sent
an identical IPv4 datagram after the monitor observed its predecessor's
slot cleared. Times below are microseconds on the serial observer's
clock in the first compact run. They include VM and harness time.

| Report | TCP sequence (hex) | Dropped | Successor inspection ended | Retry |
| ---: | --- | ---: | ---: | ---: |
| 1 | 19942732 | 230696 | 285871 | 783399 |
| 25 | 19942daa | 2256951 | 2291419 | 2788736 |
| 50 | 19943467 | 4053847 | 4094280 | 4589982 |
| 75 | 19943b24 | 6062843 | 6098336 | 6595062 |
| 100 | 199441e1 | 8027775 | 8068538 | 8563224 |

Linux retransmitted dropped requests 18, 52 and 88 with the same
sequence and payload. Its packet headers can change across attempts.
Our [observer log](results/live/observer.json) holds all 317 packets
and 101 machine samples in the first compact run.

## Failure controls

Two additional live builds flip one bit before the outer mailbox
digest is generated. One changes the [queued input](results/deny_queue.log)
and the other changes the [receive cursor](results/deny_cursor.log).
The first attempt at generation 1 in each build encounters the stock
injected invalid instruction. On retry, beta decodes the altered record
and stops at `fail handoff seal` before retiring alpha. Both exceptions
in the logs are expected. The wrapper requires the observed adoption
and the precise failure marker. These controls test detection of those
specific errors. The proof separately explains why the corresponding
fields can affect behavior.

The [manifest](results/SHA256SUMS) covers all recorded VM evidence.
The [offline verification log](results/check.log) records both widths
for 500 states, the aggregate digest for each set of 100, and the
number of matching retries. It comes from
[the archive check](https://github.com/freecomputation/theseus/actions/runs/53109846266/job/164461112547).
An early build exposed compiler-generated libc calls. The
guest now initializes its reverse buffer directly and the build checks
for unresolved symbols and SIMD registers. The temporary build also
copies the stock fixture manifest needed by the existing verifier.
One [setup run](https://github.com/freecomputation/theseus/actions/runs/53109467781)
stopped on a zlib tarball checksum mismatch before boot. The fetcher
now tries both official release sources with the same pinned digest.

## What is minimized

The boundary is immediately after report **g** has been sent, before
the endpoint polls for its ACK. Here 1 ≤ g ≤ 100. There is one 69-byte
report outstanding and one complete 32-character next request already
accepted. Sequence arithmetic is modulo 2³². The contract uses the
[fixture handshake](../host/wire.c) and the [pipeline](../flight/wire.c).
It has fixed addresses, service port 9070, a single established flow,
a fixed TCP header and a fresh poll budget on resume.

Fix the application context for a comparison. It includes g, the
alternating role, the 32 raw bytes of the current receipt and the
previously served request. The last item lets the receiver validate
the queued request. Charge every other bit available to the **TCP
decoder** that can distinguish these states. The old image, packet
log, peer, clock, timing of the transfer, RAM aliases, integrity checks
and counters supply no such side information. In particular the decoder
cannot consult the seal to infer omitted bytes. We count the separate
costs of integrity, counters and application state below.

The endpoint must expose the queued request to the next computation
and produce the correct outbound TCP packets, including a retransmission
on a quiet link. Compare these events under the same future poll results,
incoming frames and application calls. The observer sees the queued
request when the endpoint promotes it into
`conn.challenge` in `flight_resume`. If observing only at task input,
a subsequent valid ACK and the next admissible input, when needed,
let the task consume it. Retry telemetry, the memory layout, pre-cut
traffic and the physical time between polls are outside this observer.

### Theorem

For this interface consider every triple (p, I, q) independently,
where p is a nonzero 16-bit peer port, I is a 32-bit peer SYN sequence,
and q is a string of 32 lowercase hexadecimal digits different from
the previous request. Linux allocators and random generators can
restrict the set seen in practice.

To see the independence in the endpoint protocol, fix an earlier
challenge history and vary the SYN fields. Adjust subsequent wire
cursors to match. The [receipt construction](../host/kernel.c)
uses the old receipt, generation, image, task snapshot, served
request, accumulator and root. It omits the peer port, the initial sequence and the queued
request. The latter is buffered separately before the cut.
The endpoint checks q against the most recent request only. The
stricter replay rule for a peer that never repeats a request is
addressed below.

The number of distinct future behaviors at fixed context is exactly

```math
N = (2^{16}-1)\,2^{32}\,(2^{128}-1).
```

The minimum lossless fixed-width encoding has **176 bits**.

**Necessity.** Hold the incoming link silent through the first retry.
The endpoint sends the outstanding report to p with acknowledgment
number R = I + 1 + 39 + 32g. The SYN consumes one sequence position,
the initial hello consumes 39 and g subsequent requests consume 32 each.
Distinct ports or initial sequences give distinct observable headers,
since adding a fixed offset permutes the 32-bit values. For equal p
and I, different q give different promoted inputs. Every pair can
therefore be distinguished. An encoding with fewer messages than N
would assign one message to two different required continuations.
Since N / 2¹⁷⁶ = (1 − 2⁻¹⁶)(1 − 2⁻¹²⁸) exceeds 1/2, 175 bits fail.

**Sufficiency.** Retain R (32 bits), p (16) and the decoded hexadecimal
digits of q (128). Invert R to recover I. The server SYN sequence is
the fixture-specific I XOR 0x74637031. Its next sequence S equals
that value plus 1 + 69g. The outstanding segment starts at S − 69.
The three decimal digits of g, role letter, 64 lowercase hexadecimal
receipt digits and LF reproduce that segment exactly. Restore both
lengths and promote q as usual. This restores all state used in
future socket decisions. The pump initializes its decoder and idle
counter on entry and only increments the cumulative retry counter.
Induction on successive polls now gives identical outbound traffic
and deliveries for all common continuations. Equal triples suffice
and the distinguishing argument separates unequal triples. □

### How the answer changes

For any allowed subset of triples at fixed context the same proof
counts its cardinality. A fixed-width code can enumerate that subset.
For P allowed ports replace 65,535 by P. If the peer port and SYN
sequence survive independently, only **128 bits** remain. If only
the first retry header matters, the full port and sequence range needs
**48 bits**. An independently chosen server SYN sequence would add
32 bits when observers can read the retransmitted sequence. If a
fixed previous history excludes g distinct requests, replace
2¹²⁸ − 1 by 2¹²⁸ − g. With the full header range the width stays 176
for g ≤ 100.

This is a bound on an explicitly defined continuation interface.
A receiver with extra correlated information, a different observation
rule or access to another machine's history has a different problem.
General TCP with variable windows, partial segments, selective ACKs,
congestion control, option negotiation and surviving timers falls
outside the theorem. The counting argument uses ordinary future
distinguishability. Its application here separates bytes the endpoint
can regenerate from information a successor must retain.

## Two encodings of one 460-byte record

The [offline 375-byte form](replay.rs) copies bytes 0–263, packs the
next request into 16 bytes, then copies bytes 365–459. The decoder
inserts the omitted report and expands the request. The saving is
69 + 16 bytes.

The [338-byte form](codec.rs) removes a further 37 bytes. Packing the
served request saves 16, its terminator saves one, the copied generation
saves one, four redundant 32-bit words save 16 and zero alignment saves
three. All fixed-width counters in this table use little-endian order.
Ranges include their first byte and exclude their end.

| Compact offsets | Bytes | Original source and use |
| --- | ---: | --- |
| 0..108 | 108 | Generation and two task frames, 0..108 |
| 108..114 | 6 | Receive cursor and port, 112..118 |
| 114..130 | 16 | Packed queued request, 333..365 |
| 130..146 | 16 | Packed served request, 119..151 |
| 146..242 | 96 | Receipt and two task memory digests, 152..248 |
| 242..246 | 4 | Cumulative retries, 260..264 |
| 246..338 | 92 | Native registers, I/O offsets and original seal, 368..460 |

Only 108..130 supplies the 176 TCP bits. Other costs remain visible.
The full record retains the old request and receipt, copies retry
telemetry exactly and carries the original 32-byte seal. The recipient
reconstructs the state and then checks the seal. A separate mailbox
adds three 32-bit fields and a 32-byte digest. The i386 C mailbox takes
384 bytes including two alignment bytes, down from 504. The receiver
still expands to 460 bytes locally. Shared task pages, installation
images and resident runtime memory are outside these record sizes.

The [build overlay](live.sh) creates a temporary copy of the existing
harness. It changes the wire array size, replaces both byte-copy loops
with calls to the [Rust guest](guest.rs), asserts the full ABI size
and links the object. Alpha sends the compact bytes directly and beta
sends them reversed. The stock source tree is unchanged. The existing
mailbox check, rollback path, state seal, physical inspection and Linux
peer run in their original order. The monitor observes the reconstructed
460-byte state after adoption. The compact width is fixed at build time.

## Reproduce

From the repository root on Linux x86-64 with Rust, Go, Python 3 and
GNU coreutils, replay the recorded trials without a network connection.

```sh
sh minimal-tcp/check.sh
```

The existing [capstone verifier](../capstone/verify.py) checks the
packet and task histories and rejects altered transcripts. The
[Go reader](frames.go) independently relates each restored cursor to
the original SYN, checks seals, client requests and reports, and finds
a matching retry for every deliberate drop. Its SHA-256 covers the
100 original 460-byte records concatenated in generation order.
The Rust tests exercise 1,500 cases across every generation, both
roles, low and high ports, wrapped cursors and the maximum retry count.
Another test flips each of 176 bits in a valid synthetic TCP field
and checks the resulting header or delivered request. Those examples
test the implementation. The cardinality proof supplies the bound.

For fresh observations run the commands below with Docker and rustup.
The [workflow](../.github/workflows/theseus-minimal-tcp.yml) runs the
same procedure on Ubuntu 24.04. The throwaway Debian 13 container
extracts a Linux cloud kernel and matching TUN module without installing
a host kernel. It verifies the [zlib source manifest](../runtime/sources.sha256).
The Linux peer and research VM have no emulated NIC. They exchange
SLIP frames on an isolated serial link. The harness uses TUN exclusively
in the peer guest. It also runs the same native ELF separately on Linux.
Existing build and observation scripts remain prerequisites.

```sh
set -eu
out=$(mktemp -d)
rustup target add i686-unknown-linux-gnu
sh minimal-tcp/build.sh "$out/objects"
mkdir "$out/capture"
sh minimal-tcp/fetch.sh "$out/zlib.tgz"
docker run --rm -v "$out/zlib.tgz:/zlib.tgz:ro" \
    -v "$out/objects:/objects:ro" -v "$out/capture:/capture" \
    -v "$PWD:/src:ro" -w /src debian:trixie-slim sh minimal-tcp/container.sh
sh minimal-tcp/check.sh "$out/capture/run/live" "$out/capture/run/payload"
echo "$out/capture/run"
```

Recorded tools included Rust 1.100.1, host Go 1.26.11, peer Go 1.24.4,
GCC 14.2.0, QEMU 10.0.13 and Linux 6.12.124+deb13-cloud-amd64.
Package versions can move. The archive replay pins the reference ELF
digest. A different compiler can change it. New ports, challenges,
timestamps and interrupted instructions are expected. If the native
task exits before 100 timer stops the harness rejects the trial.
These experiments cover one controlled endpoint and trusted code at
a defined cut, without guarantees about arbitrary interrupted I/O,
general Linux TCP migration or fault recovery after retirement.
