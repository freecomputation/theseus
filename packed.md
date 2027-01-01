# Experiment 30 · Exact-width residuals in live kernel memory

Free Computation · Theseus · 1 January 2027

[Bit storage](exchange/packed.rs) · [Recovery](exchange/residual.rs) ·
[Go observer](exchange/verify.go) · [All 300 expected cuts](exchange/widths.csv) ·
[Recorded output](packed-results.txt) · [Continuum of limiting rates](continuum.md)

In [Experiment 29](live.md) every missing request used a 32-bit slot.
Here each handoff appends exactly k physical bit positions to a shared
stream. The next field begins at the very next bit. There is no per-record
padding or length field. The observer checks the actual guest bytes
before the successor decodes them.

## Measurements

| 100 handoffs | Widths | Payload bits | Minimum bytes | Unused final bits | Bytes saved vs 100 slots |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | 22–32 | 2,749 | 344 | 3 | 56 |
| Stress | 1–32 | 1,639 | 205 | 1 | 195 |
| Width sweep | every 1–32 | 1,632 | 204 | 0 | 196 |

The sweep covers every possible field width and fills its 204-byte
allocation exactly. Its first request takes bits 0 through 31. The
second occupies bit 32. The third occupies bits 33 and 34 in that same
byte. All three traces exercise every starting bit offset modulo eight.

**Scope of the saving.** The comparison is with keeping 100 separate
32-bit residuals. Experiment 29 reused one slot. This experiment retains
a log of all 100 fields so that sharing is observable. It consumes more
peak residual RAM than a single reusable slot. It does not reduce the
VM's 64 MiB allocation, count CPU temporaries or imply single-bit bus
transactions. The reader still needs the matching checkpoint and disk
observation at each cut. The log alone cannot replay an execution.

## Protocol

The prior state, command and disk contract is unchanged from
[Experiment 28](residual.md). Write d for the prior generation and x
for the request. The sender computes y = x XOR (x + d) modulo 2³².
The field contains the bits of x where y has zeroes below the high
bit, followed by the high bit of x. Its length is 32 minus the number
of ones in the low 31 bits of y. Exactly 2^k requests give the same
observation and distinct next streams. A fixed-length field for this
observation requires k bits, even with earlier fields held fixed.

The shared checkpoint starts at physical 0xa00000. The first word
uses bits 0–2 for the prior cursor, 3–9 for d, 10–21 for the starting
bit offset, 22–29 reserved zero, 30 for the command and 31 for
publication. The second word holds the prior stream. The offset is
known before the request arrives. QMP checks that checkpoint before
sending input. Both command and publication are clear at this point.

The stream begins at 0xa00008. Bit p is bit p modulo eight of byte
floor(p/8), least significant bit first. Both kernels check capacity
before writing, then use masked volatile byte updates to preserve
neighbors. The sender publishes the command and validity bit last.
The legacy inbox stays empty. The successor clears the outgoing slot
and pauses for inspection. The peer reads the checkpoint, full stream
allocation, four guard bytes, old slot and inbox through QMP. It compares
the stream with independently packed bytes including the unused bits
initialized to 0xa5. It returns the same serial nibble b at every pause.
No length, request or offset is sent in the acknowledgement.

The successor reads the first written sector through IDE, derives y
and k, reads exactly the selected field and reconstructs the request.
The next checkpoint advances the offset by k. Each accepted handoff
adds one 512-byte read. The publication bit is a marker only. This is
a trusted, cooperative, single-CPU experiment with completed writes.

## Fixtures and controls

The [generator](exchange/widths.py) tracks reachable carry and changed-bit
counts for the low 31 bits. It constructs requests realizing the target
widths, then varies free positions without changing y. The sweep uses
32, 1 through 30, another 30, 31, sixty-six 16s and a final 18.
The peer supplies requests from this fixture and compares the resulting
offsets and widths. The guest receives neither the schedule nor a
table of expected widths. The reference and stress inputs follow
the original peer logic.

## Run record

The [first run](https://github.com/freecomputation/theseus/actions/runs/53196514529)
passed 25 boots. The [31-boot run](https://github.com/freecomputation/theseus/actions/runs/53196663760)
added six tight-allocation tests. It retained all 16 earlier regression
boots, added a steady sweep baseline, 12 valid packed runs and two controls.
Each trace ran in both starting orders with a 400-byte capacity and again
with the whole-byte minimum shown above. The tight capacities were chosen
from the known traces. A different workload can exceed them.

Across 1,200 successful packed replacements every valid run matched its
uninterrupted baseline on all 101 reports and disk images. Every field
passed the sealed-memory check. Each run ended at 4,003 instructions and
500,500. The records exclude the final halt from the handoff count.
The sweep-a baseline has no residual buffer. Its original log printed
the peer's 400-byte default for allocation. The main verifier reports
zero for that field.

* **One-bit substitution.** On the second sweep handoff the B sender
  flips the entire one-bit field. The first two disk images and reports
  still match. The request recovered from 0xffffffff becomes 0x7fffffff.
  All 99 subsequent reports diverge exactly as predicted. This control
  is excluded from the valid replacement count.
* **Insufficient capacity.** A 31-bit limit on the first 32-bit field
  leaves the entire buffer and guard unchanged, skips publication and
  causes B to reject before another request. QEMU exits with status 35.
  The limit is in bits within four addressable bytes.

## Reproduce

Use the [Experiment 29 environment](live.md) and Python 3.10 or later.
Run from the repository root with the supplied disposable scratch disks.

```sh
rustup target add i686-unknown-linux-gnu
python3 exchange/widths.py | cmp exchange/widths.csv -
python3 exchange/rates.py | cmp exchange/rates.txt -
make check-exchange
```

The [workflow](.github/workflows/theseus-exchange.yml) compares the
reference trace, the earlier summaries and the packed results with
the recorded run. The [mathematical note](continuum.md) separates
the discrete measurements from the limiting claims. The tests cover
neither power loss nor adversarial substitution, concurrent ownership,
arbitrary operating systems or historical priority.
