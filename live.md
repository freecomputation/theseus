# Experiment 29 · Recovering a live handoff from disk

Free Computation · Theseus · 1 January 2027

[Kernel](exchange/kernel.rs) · [Encoder and decoder](exchange/residual.rs) ·
[Independent peer](exchange/verify.go) · [200 checked rows](exchange/live.csv) ·
[Run log](live-results.txt) · [Experiment 28 proof](residual.md)

## Question

Can the incoming kernel determine the missing request and resume the
correct stream without receiving the updated stream word? The conditions
are one trusted checkpoint taken **before** input, a known command, a
completed write and the free bits identified by [the proof](residual.md).
Both [Experiment 27 kernels](exchange/) now implement this contract.

## Protocol

1. Before printing `ready`, the active kernel writes two words at
   physical 0xa00000 in shared RAM. They hold the prior generation
   shifted left three bits with the old cursor in the low bits, and
   the prior stream. QMP verifies both words before the peer sends input.
2. The peer sends a 32-bit request x and a command selecting one or two
   sectors. The kernel dispatches the tasks, writes the sectors, flushes
   and verifies them as before. For prior generation d the sender computes
   y = x XOR (x + d) with 32-bit wraparound. It packs the bits at zero
   positions of y below bit 31, then the high bit. It writes this code
   and the command to the successor's inbox and publishes a constant tag
   last. No width field, updated stream or stream checksum is sent.
3. The successor installs its mappings and clears the outgoing 512 KiB
   slot before decoding. It reads the first written sector at LBA 8 plus
   the old cursor through its own IDE driver. A uses 16-bit PIO and B
   uses 32-bit PIO. It checks the other 127 words against the sector
   pattern and removes the known sector, generation, arithmetic sum and
   rotated previous stream terms from the first word to recover y.
4. The receiver inserts the packed bits and derives forced bits from
   the next carry. It rejects nonzero padding or an inconsistent y,
   recomputes the stream, rebuilds the arithmetic registers and advances
   the generated cursor model. The receiver emits a diagnostic report
   with generation, first word, y, width, code and recovered request.
   The peer never supplies these values during recovery.
5. The receiver installs the tasks, clears its inbox and publishes
   the next checkpoint before accepting a new input. As in Experiment
   27, the final halt at report 101 has no successor.

## What the measurements count

The residual occupies a **fixed 32-bit slot** even when only one bit is
meaningful. Each inbox is 12 bytes including a command word and tag.
The prior checkpoint takes another 8 bytes. Together that is 20 bytes
of reserved data, compared with the earlier 16-byte compact frame
without a separate checkpoint. Each successful recovery adds one
512-byte read. The experiment measures the conditional information
required and the cost of obtaining it. It makes no claim of a smaller
physical footprint, speedup or durable crash recovery.

The reference fixture is the original 101-request exchange. The stress
fixture cycles through zero, all ones, the high bit, the largest signed
positive word, −d, 1−d and alternating bit patterns. One single-sector
write followed by two-sector commands forces repeated wraparound.
The checked rows in [live.csv](exchange/live.csv) give the starting
logical sector, first word, observation, width, packed code, request
and resulting stream. Words are hexadecimal. The file is an expected
fixture checked by the peer, never an input to the guest.

## QEMU results

The [16-boot run](https://github.com/freecomputation/theseus/actions/runs/53195630384)
passed the nine earlier cases and seven additional boots. **All 400
valid live recoveries** across four switching runs matched their
uninterrupted references at every one of 101 reports and disk images
per run. Each finished at instruction 4,003 with sum 500,500.

| Input | Boot order | Handoffs per boot | Width range | Total bits per boot | Extra bytes read per boot |
| --- | --- | ---: | ---: | ---: | ---: |
| Reference | A first and B first | 100 | 22–32 | 2,749 | 51,200 |
| Stress | A first and B first | 100 | 1–32 | 1,639 | 51,200 |

The reference matched both uninterrupted builds. The stress reference
ran A alone. In stress generation 2, adding one to 0xffffffff wraps to
zero. The observation is 0xffffffff. The low 31 input bits are forced,
leaving only the high bit to transmit. At generation 1 every request
gives the same observation and all 32 bits are needed.

### Two live controls

* **flip** changes the high residual bit after the first write. The
  disk still matches at that boundary. The successor reconstructs
  0x62786274 instead of 0xe2786274. Both requests are compatible.
  The next ready stream differs, and reports 2 through 101 all diverge.
  The second stream is 0x67e8761c versus 0x67e8760c. The arithmetic sum
  still finishes at 500,500. This is an intentional undetected substitution.
* **spoiled** rewrites the first sector after readback using a pattern
  with its low bit changed before rotation. The sector is internally
  consistent but now implies y = 1 at d = 0. B rejects it before
  dispatching a request, with QEMU exit status 35.

### Development history

The [first](https://github.com/freecomputation/theseus/actions/runs/53195443433)
and [second](https://github.com/freecomputation/theseus/actions/runs/53195577025)
attempts exhausted the one-million-poll IDE wait in earlier tests
(wrongcursor and ab). Neither reached the new cases. The
[change](https://github.com/freecomputation/theseus/commit/8ae5a07e7f0d06a0c18fd303d576f416b2c3aa85)
raised the bounded limit to ten million and added status diagnostics.
The specific cause of the delay was not established. The runner retains
its 90-second limit per VM.

## Reproduction and limits

From the repository root on Linux x86-64 with Rust, GNU binutils,
Go, Make and QEMU system x86 installed, run

```sh
rustup target add i686-unknown-linux-gnu
make check-exchange
```

Use only the [disposable runner](exchange/run.sh). Each boot gets a
fresh 1 MiB scratch file, 64 MiB RAM, a single CPU, TCG, no network,
and no physical block device. The guest issues direct IDE writes.
The [workflow](.github/workflows/theseus-exchange.yml) also checks the
pinned generated cursor module and the original regression summaries.
The separate [host replay](residual.md) provides the enumeration tests.

The peer compares each ready state and the entire disk after each
successful request, checks the inactive slot, mappings, task words and
inbox via QMP, and samples QEMU block counters. For successful handoffs
the read delta must cover the original readback plus exactly 512 bytes.
The log's PASS reads and writes count workload commands. RESIDUAL
counts the extra reads separately in bytes. Early rejection is checked
by serial response, exit status and final disk contents.

The checkpoint is trusted volatile RAM. Ordering is cooperative and
single-core. The tag marks publication and provides no authentication.
Only the first sector is needed for recovery. A second sector is checked
by normal readback and the external disk comparison. These tests do
not establish recovery after power loss, arbitrary corruption, concurrent
writers, arbitrary kernels or failure during I/O. They do not establish
historical priority.
