# Recovering an unfinished write when the cursor is lost

**Free Computation · 1 January 2027** · [Measurements](results.csv) · [Rust records](record.rs) · [Trial controller](trial.rs) · [Previous experiment](../pending/)

After a driver has written part of a 4,096-byte request, a replacement
can produce the right file and still write at the wrong offset. In six
control trials the final contents matched exactly. A trace of the
backing-store calls exposed a repeated write in all six.

The [previous experiment](../pending/) supplied the completed byte count
to the successor. Here the successor receives a fixed-width record
without a separate cursor. One extra bit over the longest remaining
payload suffices for exact resumption, even under an update rule that
only clears bits, provided we are free to choose the layout.

## Contract

Use eight sectors of 512 bytes each. A handoff can occur after any one
of the first seven sectors has completed. Let $d$ be that boundary in
bytes. The disk is stable, the writer is exclusive and no backing call
is outstanding. The request size, base offset, handle, decoder and
initial counters are fixed. Every possible payload is allowed. There is
no client replay, progress field, variable record length or other source
of information about the unwritten suffix or cursor.

The successor can read the disk. Under the **contents** contract, it can
rewrite earlier bytes without any additional visible effect. Only the
final contents matter. Under the **exact** contract it must also start
its next write at $d$ and continue forward without rewriting completed
bytes. It must finish the request under the original handle. A mode is
fixed before the experiment and cannot encode information about a trial.

Let $K=8(4096-512)=28{,}672$. The following are exact worst-case widths
of a persistent record in this model. The code uses whole bytes on the
pipe and fixes unused high bits to zero. These widths exclude the disk,
scratch space, the reconstructed internal driver snapshot and metadata
fixed by the contract.

| Contract and layout | Minimum bits | Extra bits above K | Bytes sent | Trial mode |
| --- | ---: | ---: | ---: | --- |
| Contents, replay allowed | 28,672 | 0 | 3,584 | Replay |
| Exact, flexible layout | 28,673 | 1 | 3,585 | Marker |
| Exact, literal payload, completed positions zero | 28,675 | 3 | 3,585 | Binary |
| Same literal layout, record can only clear bits | 28,678 | 6 | 3,585 | Unary |
| Exact, flexible layout, record can only clear bits | 28,673 | 1 | 3,585 | Oriented |

## Proofs and encodings

**Contents.** Fix one surviving disk. At $d=512$ all $2^K$ suffixes
are possible, with different required readbacks, so at least $K$ bits
must survive. For every later boundary, read the already written part
after byte 512 from disk and concatenate it with the remaining suffix.
This gives the desired last 3,584 bytes. Restart at byte 512. This is
valid only when repeated writes and synthetic progress counters are
unobservable.

**Exact resumption.** Use the same disk at every boundary by choosing
each completed prefix to agree with it. For a fixed boundary two
different suffixes give different final contents. Across boundaries the
first required write offset differs, even for identical final contents.
The number of distinguishable cases on that one disk is therefore

$$
M=\sum_{j=1}^{7}2^{4096j},\qquad 2^K < M < 2^{K+1}.
$$

This is the [future behavior criterion](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/retention.md)
applied to two different observations. Any fixed-width exact record
needs at least $K+1$ bits. For a suffix of $s$ bits, store $K-s$ zeros,
one marker bit and the suffix. Its first one determines $s$ and hence
$d$, even for an entirely zero payload. The byte implementation puts
the marker in the low bit of a byte at a sector boundary.

**Literal layout.** Reserve $K$ fixed positions for the last seven
sectors. Keep the unwritten bytes in place and zero each newly completed
extent. With an all-zero request and disk these positions are identical
at all seven cuts. Separate metadata needs at least
$\lceil\log_2 7\rceil=3$ bits. The number of completed sectors minus
one attains the bound.

**Literal layout with deletion only.** Now require one running record
that advances through all seven cuts. After initialization, each stored
bit can change only from one to zero. On the same zero request, six
strict transitions force at least six metadata bits since each transition
must clear a previously set bit. The sequence
`63, 31, 15, 7, 3, 1, 0` attains the bound.

**Flexible layout with deletion only.** The extra six bits above are
specific to the literal layout. At the first cut, encode sector two
verbatim or complemented, choosing the version with at least 2,048 ones
and leaving ties unchanged. Use one extra bit for the orientation.
Keep sectors three through eight verbatim.

At the second cut, clear the orientation bit and all but five ones in
the encoded second sector. At each subsequent cut clear one of those
remaining ones and the next completed sector. The number of ones in
the second sector now tells the decoder where to resume.

| Second-sector weight | Completed sectors |
| --- | --- |
| 2,048 to 4,096 | 1, recover the sector using the orientation bit |
| 5, 4, 3, 2, 1, 0 | 2, 3, 4, 5, 6, 7 respectively |

Each transition only clears bits. The exact-resumption lower bound
still applies. This proves $K+1$ is sufficient and necessary. The
positions of the surviving ones can depend on the completed sector.
This encoding gives no guarantee of secure deletion.

## Experiment 22b

[First complete run](https://github.com/freecomputation/theseus/actions/runs/53107567920) ·
[Replication](https://github.com/freecomputation/theseus/actions/runs/53107710650) ·
[CSV](results.csv) · [Build and test](run.sh)

We used the unchanged [CSM v1 and v2 drivers](https://github.com/freecomputation/theseus-csm/blob/fcd319578a068da66b57a42c2ddef87a1318efef/block/driver.go)
and the [Experiment 22 bridge](../pending/bridge.go). The old bridge
exports the remaining suffix and waits for v1 to exit. The controller
checks the surviving disk and combines the written portion with the
exported suffix to reconstruct the record as it would stand at that
cut. The controller keeps the expected data only for comparison.

A new Rust process receives the record on standard input and a fixed
mode name. It gets no cut, trial label or expected output. It decodes
the record and calls the existing Go bridge with the resulting offset
and suffix. The bridge constructs the full v2 snapshot and reads the
completed block back through the device. The observer checks both guard
sectors, every returned byte and every positional write issued by
the successor under `strace`. The CSV records offsets relative to the
start of the request. Each pair in the last column gives offset + length.

Each series used four inputs and all seven cuts. The zero input leaves
the whole target blank. The shared input writes nonzero data only in
the final sector, giving the same original request and identical disk
image at every cut. The hidden input keeps the completed prefix zero
and varies the unwritten data with the cut. The patterned input includes
nonzero completed bytes, which catch incorrect reconstruction for replay.

| Per series | Trials | Correct final data | Correct first offset | Rewritten bytes |
| --- | ---: | ---: | ---: | ---: |
| Replay permitted | 28 | 28 | 4 | 43,008 |
| Marker | 28 | 28 | 28 | 0 |
| Binary | 28 | 28 | 28 | 0 |
| Unary | 28 | 28 | 28 | 0 |
| Oriented | 28 | 28 | 28 | 0 |
| Substitute a valid earlier record | 6 | 6 | 0 | 10,752 |

For the last row we gave the successor the marker record for the first
cut at each later cut of the shared input. The final image stayed
correct even when the first write was wrong. For example, at $d=3584$
the substituted record caused 3,072 bytes to be written again. The
one-bit overhead distinguishes legal progress positions. It does not
authenticate the record.

The two complete series produced [identical CSV data](results.csv).
SHA-256 was `025528c730f052182f95526ce9f9043a5ad3ab04d010410393dd2e64b53a1316`.
Earlier attempts stopped at the trace parser on an unnamed thread
detach diagnostic. The reader now ignores that diagnostic and checks
the full ordered list of writes and their return values.

The Rust tests advance all five records through all seven cuts for
one example at each of the 4,097 possible second-sector weights.
These 143,395 round trips include direct bitwise checks of both
clear-only transitions. Tests also reject malformed lengths, padding,
marker positions, illegal counts and nonzero cleared ranges where
the layout requires them. The proofs address arbitrary data.

## Reproduction and limits

Use a clean [theseus-csm checkout at the pinned revision](https://github.com/freecomputation/theseus-csm/tree/fcd319578a068da66b57a42c2ddef87a1318efef)
next to theseus. Run from the theseus root on Linux amd64 with Make,
Git, Rust, Go and permission to trace your own child processes. The
hosted runs used Ubuntu 24.04, Rust 1.100.1, Go 1.26.11 and strace 6.8.

```sh
make check-recovery
```

The [workflow](../.github/workflows/theseus-recovery.yml) checks out
the pinned driver revision, builds the programs and compares a fresh
series with the archive. All writes target temporary regular files.

This is a process-replacement experiment between completed backing calls.
The clear-only rule is a property of transitions between logical records.
We did not measure flash behavior, atomic record updates, power loss,
physical devices or recovery from a partially completed syscall.
