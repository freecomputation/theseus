# Experiment 22 · What must survive an unfinished write?

Free Computation · 1 January 2027

A driver writes 512 bytes of a 4,096-byte request and exits. A new
process can finish the write with **3,584 bytes of request payload**
from the handoff, given a known cursor, fixed request metadata and
the surviving disk. This is the exact worst-case payload requirement
when every possible suffix must be recoverable and no other source
can supply it.

[Measurements](results.csv) · [First run](https://github.com/freecomputation/theseus/actions/runs/53105302910) ·
[Replication](https://github.com/freecomputation/theseus/actions/runs/53105431449) ·
[Rust controller](run.rs) · [Go bridge](bridge.go)

## Observation

We changed drivers at all seven interior sector boundaries. At each
boundary we used two requests identical through the first 4,095 bytes.
Their final bytes were 108 and 109. The observer required one write
completion under the original handle, correct byte counters and exact
readback of the whole block. It also checked the surrounding guard
sectors.

| Bytes written at handoff | Stock request bytes | Payload passed to fresh process | Correct compact readbacks | Wrong readbacks with final bit cleared |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 4,096 | 3,584 | 2 / 2 | 1 / 2 |
| 1,024 | 4,096 | 3,072 | 2 / 2 | 1 / 2 |
| 1,536 | 4,096 | 2,560 | 2 / 2 | 1 / 2 |
| 2,048 | 4,096 | 2,048 | 2 / 2 | 1 / 2 |
| 2,560 | 4,096 | 1,536 | 2 / 2 | 1 / 2 |
| 3,072 | 4,096 | 1,024 | 2 / 2 | 1 / 2 |
| 3,584 | 4,096 | 512 | 2 / 2 | 1 / 2 |

The first run and replication produced byte-identical CSV files. Per series, all
14 stock swaps and 14 compact recoveries passed. The decoder rejected
28 malformed messages, one byte short or long for each compact case,
before opening the disk. The controller checked that the disk stayed
unchanged after each rejection.

In the 14 deliberate erasure controls, both members of each pair
delivered the same message and returned 108 as the final byte. All
14 writes completed. Seven readbacks were wrong by one bit. A
completion-only observer would have missed every discrepancy.

## Minimum retained payload

Fix the write length $L$, cursor $d$, all request metadata and the
backing-store image at the handoff. Assume an exclusive writer, a
completed backing-store call, exact recovery for arbitrary byte strings
and no replay, side channel or additional copy available to recovery.

**Lower bound.** There are $2^{8(L-d)}$ possible unwritten suffixes.
Take any two distinct suffixes and supply the same continuation to
each machine, finishing the write and reading the block. The required
readbacks differ. If the two histories left the same recovery state,
a deterministic successor would return the same bytes for both.
Thus the surviving state must distinguish all these possibilities,
requiring at least $8(L-d)$ bits in a fixed-size payload record.

**Construction.** Send the $L-d$ unwritten bytes verbatim. Read the
completed prefix from the surviving disk, reconstruct the original
request and resume at $d$. The prefix is already present and every
remaining byte has its specified value. This attains the bound.

At the first cut the bound is 28,672 bits. The argument covers all
possible suffixes. The paired trials test the implementation and give
specific witnesses for the [observable behavior criterion](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/retention.md).
With only two known possible requests, a single distinguishing bit
could suffice. The measured sample alone cannot establish the bound.

## What crosses the boundary

The experiment builds the unmodified
[theseus-csm driver](https://github.com/freecomputation/theseus-csm/blob/fcd319578a068da66b57a42c2ddef87a1318efef/block/driver.go)
as v1 and v2. The old driver handles one sector per step, the new one
up to two. All trials use a temporary regular file with one guard sector
on either side of the request.

- **Stock.** The [existing supervisor](https://github.com/freecomputation/theseus-csm/blob/fcd319578a068da66b57a42c2ddef87a1318efef/block/device.go)
  calls `Device.Swap` during the write. The exported request contains
  all 4,096 bytes. The bridge checks the process change, snapshot,
  completion and subsequent read.
- **Compact.** The bridge exports the pending v1 request, keeps only
  the suffix for delivery, closes v1 and waits for it to exit. The Rust
  controller waits for the bridge to exit and checks the partial disk.
  A fresh bridge receives only the suffix on standard input, plus the
  mode, known cursor and disk path as arguments. It reconstructs the
  full v2 snapshot locally. The controller keeps the expected bytes
  for comparison and never supplies them as a recovery service.
- **Erase.** Repeat the compact procedure with the low bit of the final
  byte cleared. This preserves the message length and merges the pair.
  The controller compares the readback against the original input.

The CSV counts request payload at the specified boundary. It excludes
framing, metadata, RAM use, disk reads and the full internal Gob
snapshot used by v2. The compact path uses a separate bridge. Stock
CSM remains unchanged. These measurements cover orderly process
replacement between completed calls. They leave interrupted system
calls, power loss, hardware I/O and crash durability untested.

## Reproduction

Place a clean [theseus-csm](https://github.com/freecomputation/theseus-csm/tree/fcd319578a068da66b57a42c2ddef87a1318efef)
checkout at the pinned revision next to theseus. From the theseus
repository root run the following commands on Linux with Git, Make,
Rust and Go installed.

```sh
git -C ../theseus-csm rev-parse HEAD
make check-pending
```

The expected revision is `fcd319578a068da66b57a42c2ddef87a1318efef`.
The [runner](run.sh) checks the revision, builds both drivers and runs
six existing CSM block tests before the new series. The Make target
compares all 42 rows to the archived CSV. The [workflow](../.github/workflows/theseus-pending.yml)
checks out both repositories automatically. Recorded runs used
GitHub-hosted Ubuntu 24.04, Rust 1.100.1 and Go 1.26.11.

The SHA-256 of the CSV is
`ff7d2fadb2dfae4361b2a20d5833a95866d60e7e1219639abcd464ce700feddd`.
