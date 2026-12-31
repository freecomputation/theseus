# the 100th handoff

[watch the timed replay](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-capstone-720p.mp4) · [partial output trial](payload/) · [replay code](verify.py)

one emulated x86 machine booted once. two builds of a research os
exchanged control 100 times while a native compression process, a
theseus-ccm program and a stream accumulator ran. a separate linux
client sent fresh challenges over one tcp connection. each kernel
handed its successor an unacknowledged report and the next request.
all 101 reports arrived once and in order. the client saw one handshake
and no reconnect, fin or reset through its final observation.

## the three runs

| observation | [first run](results/) | [repeat](repeat/) | [partial output](payload/) |
| --- | ---: | ---: | ---: |
| linux reference and peer | 6.12.107 | 6.12.117 | 6.12.107 |
| client port | 48311 | 39679 | 43461 |
| accepted switches | 100 | 100 | 100 |
| failed attempts recovered | 3 | 3 | 3 |
| distinct interrupted instruction addresses | 41 | 39 | 31 |
| zpipe input consumed at switch 100, bytes | 16,384 | 81,920 | 131,072 |
| zpipe output at switch 100, bytes | 0 | 65,569 | 114,757 |
| final output, bytes | 131,118 | 131,118 | 131,118 |
| repeated data segments, server / client | 5 / 3 | 5 / 3 | 7 / 4 |
| median client read gap, ms | 165.556 | 141.097 | 375.780 |
| 99th percentile, ms | 764.542 | 694.086 | 1,067.400 |
| maximum, ms | 956.979 | 758.411 | 1,302.017 |

the client measured 100 intervals between completed report reads per
trial. they include computation, emulation, instrumentation, delayed
acknowledgments and deliberate losses. they cannot isolate the time
spent switching kernels. applications pause during transfer.

the third run starts timer interrupts only after a complete 16 kib
block has been emitted. the monitor read the compressed bytes from
physical memory after every handoff, from 16,386 bytes at the first
to 114,757 at the last. it compared all 100 prefixes with a separate
linux execution. repeated prefix lengths are valid while the compressor
works between writes. at exit all three runs matched the full linux
output byte for byte and decompressed to the original 131,072 bytes.

## what moves

- the [native filter](../native/) is a statically linked linux i386
  zpipe executable built from unchanged upstream sources with a small
  startup routine and libc subset. the same elf runs on linux and both
  research kernels. the [scheduler](schedule.h) uses a one-shot pit
  interrupt to preempt user instructions. it saves integer registers,
  instruction and stack pointers, flags and file offsets. stack, heap
  and compression state stay in ram. there are no application handoff
  calls. only read, write and exit are supported. the two other tasks
  yield at defined boundaries.
- each [kernel](../host/kernel.c) brings its own stack, tables, read-only
  root, init and handoff code. alpha uses segmentation. beta enables
  paging, remaps the task frames and changes the scheduling order.
  the ccm interpreter advances 40 steps per round and three in the
  last. each report binds its 136-byte checkpoint to the client
  challenge, accumulator, kernel, root, generation and prior report.
  zpipe uses separate in-memory input and output. the tcp connection
  carries the challenge and report traffic.
- at each jump, the [tcp implementation](../flight/) passes the exact
  69 unacknowledged bytes, sequence cursors and next 32-byte challenge.
  the serial relay drops five server and three client packets per run.
  it can delay returning packets until the monitor finishes sampling.
  the [ungated control](../flight/ungated/) tests the endpoint without
  this delay in a separate two-task run.
- the [coordinator](transfer.h) runs inside each kernel. the outgoing
  slot keeps its own stack and mailbox until acceptance. the two
  builds serialize the record in opposite byte orders across the whole
  record. the recipient decodes it into its own slot and verifies it.
  state ownership alternates between 0x215000 and 0x415000. the new
  kernel clears the previous 128 kib runtime slot, including the old
  coordinator and mailbox. the first kernel clears the 64 kib loader.
  both pristine installation images and the agreed handoff format
  remain available. no resident external kernel dispatches the jumps.

## rollback before commit

the first attempt at switch 1 executes an invalid instruction after
the candidate installs its cpu tables. switch 2 stalls with interrupts
enabled until a timer expires. switch 3 receives a damaged transfer
record. in each case the [return path](transfer.S) restores the old
stack. the outgoing kernel restores its tables and memory mapping,
revalidates the frozen state and retries from the clean image. the
client gets one report per generation.

this covers three specific faults with trusted code before commit.
the recovery path relies on working exception and interrupt handlers.
it cannot recover arbitrary damage, a cpu hung with interrupts disabled
or a fault after retirement. the fixture has one cpu, fixed addresses,
a bounded tcp implementation and no floating point or simd workload.

## reproduce and inspect

from the repository root, run the following offline.

```sh
make check-all
python3 -m capstone.verify --payload capstone/payload
```

each trial includes the serial log, client log, packet trace with
monitor samples and 100 saved register and queue records. the live
[observer](run.py) reads the cpu mode, active image, cleared slot,
cleared loader and saved state using qmp. it does not write guest
memory or select a kernel. the offline check reconstructs the expected
states and streams, checks the saved observations and rejects changes
to event order, registers, queue contents, file offsets and digests.
it cannot repeat the live memory reads. the payload check also
recomputes every prefix digest.

for a fresh trial, use the [host prerequisites](../host/README.md#reproduce)
and [native build setup](../native/README.md). set `ZLIB` to the
extracted zlib 1.3.1 directory. use a new destination for each run.

```sh
make capstone
python3 -u -m capstone.run --save build/from-entry
make bare
```

the first command selects the partial output test. the second arms the
timer from entry. timer locations vary with emulation speed. an early
exit before all 100 switches fails the test. the last command boots
the separate [standalone cd](../bare/) with instruction counting and
no network. the [three-kernel chain](../bridge/) is another experiment.

## terminal recording

the [terminal recording](../demo/README.md) runs both the three-kernel test and
a fresh 100-switch trial. its raw terminal stream and both sets of
machine evidence are separate from the three captures above.

> “The operating system is a temporary condition of a computation’s existence.”
>
> — freecomputation
