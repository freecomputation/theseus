# Experiment 31 · Reclaiming a residual after the handoff

Free Computation · Theseus · 1 January 2027

[Implementation](exchange/packed.rs) · [Decoder](exchange/residual.rs) ·
[Peer](exchange/verify.go) · [38-boot log](ring-results.txt) ·
[Verification](https://github.com/freecomputation/theseus/actions/runs/53198608368)

**Six switching runs completed 600 handoffs with one four-byte circular
residual buffer.** Every accepted field was reclaimed before the next
request. Both starting orders matched their steady references at every
one of 101 reports and disk images per run.

| Workload | Bits passed per run | Fields crossing the end per run | Previous tight log | Reusable buffer |
| --- | ---: | ---: | ---: | ---: |
| Reference | 2,749 | 82 | 344 bytes | 4 bytes |
| Stress | 1,639 | 47 | 205 bytes | 4 bytes |
| Width sweep | 1,632 | 49 | 204 bytes | 4 bytes |

## Proof

There is one outstanding handoff. The prior state and command are
known and the matching sector remains readable. No other channel can
encode the current request. At an observation admitting 2^k distinct
required continuations, fixed residual capacity must be at least k.
At d = 0 the disk observation is independent of the request and every
32-bit stream word can occur. Thus the worst cut needs 32 payload bits.

Conversely, store bit i of a field of width k at (p + i) mod 32.
Coincident positions i and j differ by a multiple of 32. Since
0 ≤ i,j < k ≤ 32, they are equal. The successor extracts exactly those
bits using the width computed from the disk observation. The
[decoder proof](residual.md) recovers the missing request. Once decoded
locally the field can be retired and p advanced by k modulo 32. Before
any new request the kernel records the new checkpoint. Induction gives
reuse for every legal finite trace. Peak provision equals max k, while
the online [retained log](packed.md) uses the sum of k.

## Checks and limits

The [runner](exchange/run.sh) keeps all 31 earlier boots. Each new boot
exercises all 32 offsets and 32 widths with zero, all ones and a masked
pattern, giving 3,072 placement cases. These check layout, rejection of
a second append while published, extraction, retirement, offset and guard.
Zero width, width 33 and offset 32 are rejected separately. Placement
tests use synthetic masks. Live tests use the actual IDE sector.

Before recovery QMP reads the checkpoint, the four bytes at 0xa00008
and adjacent guard. The peer also verifies the cleared outgoing slot
and empty legacy inbox. After decoding, the guest clears publication,
restores 0xa5 to the four bytes and prepares the new checkpoint. The
peer checks this before the next input. A published field equal to the
test pattern is valid. In the dirty control one byte is changed before
staging. The sender refuses publication and the successor exits with
status 35 before a second request.

The 8-byte checkpoint retains generation, cursor, prior stream, offset,
command and publication. The four-byte guard is instrumentation.
Each successful handoff adds a 512-byte read. The 12 shared data bytes
exclude guest execution space, disk, templates and diagnostics. Earlier
fields are lost. This single-core experiment assumes trusted sequential
operation and excludes concurrent publishers, arbitrary corruption and
a crash between retirement and the next checkpoint.

Use the [Experiment 30 environment](packed.md) and run
`make check-exchange` from the root with the disposable QEMU runner.
The [workflow](.github/workflows/theseus-exchange.yml) compares the
RING rows and earlier regressions with the archived records.
