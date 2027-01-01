# Exchanging two kernels in one virtual machine

Free Computation · theseus · Experiment 27

[Experiment 36](../lazy.md) extends the suite to 158 boots. The
receiver reads byte seven only for a tentative prefix repair. See
the [record](../lazy-results.txt) and [interactive example](https://freecomputation.org/last-bit.html).

[Experiment 35](../split.md) extended the suite to 144 boots. A
[second decoder](split.rs) uses the same six bytes to correct a damaged
message even when the starting identity is wrong. A 49th transmitted bit
guarantees rejection of every double frame error with either estimate.
See the [full record](../split-results.txt) for the 36 new positive
boots and four controls.

[Experiment 34](../side.md) extended the cumulative suite to 104 boots.
The [six-byte codec](side.rs) includes the receiver's estimate in
the error check. It corrects one damaged frame bit or one bad estimate.
The combination is rejected. See the [104-boot log](../side-results.txt).

[Experiment 33](../phase.md) brought the cumulative suite to 83 boots.
One frame uses 49 bits for single-error correction and double-error
detection. In the other the kernels know the starting owner and
alternate strictly. This reduces the minimum to 48 bits. The schedule
mismatch control shows why this matters. See the [83-boot log](../phase-results.txt).

[Experiment 32](../shield.md) reached 53 boots and corrected any one
flipped bit in a six-byte private frame. See the [53-boot log](../shield-results.txt).
Neither experiment uses the preceding checkpoint or disk to decode.

[Experiment 31](../ring.md) extends the suite to 38 boots and reuses
one four-byte residual buffer.

[Experiment 30](../packed.md) extends the suite to 31 boots and checks
the packed fields in physical guest memory before decoding.

[Experiment 29](../live.md) extends this runner to 16 boots. The
original nine cases and their recorded results are retained below.

Can a computation change its coordinator, scheduler, memory manager and
device implementation at the same boundary? We tested this in a
single-processor x86 virtual machine. Each kernel is an independently linked
build of [the same Rust source](kernel.rs). Neither runs as a process in a
guest operating system.

[Series record](record.md) · [Reports](results.csv) · [Nine-boot run](results.txt) · [Reproduce](#reproduction)

**Four runs of 100 replacements each matched both uninterrupted kernels
on every committed report and disk image.** The arithmetic sum alone
would have missed two deliberately altered handoffs.

## What changes

| Component | A | B |
| --- | --- | --- |
| Active 512 KiB region | 0x200000 | 0x400000 |
| Coordinator | Load the other image forward, then stage the state | Stage the state, then load the image backward |
| Memory | Allocate low first, map 16 MiB with 4 KiB pages | Allocate high first, use four 4 MiB pages for the identity map |
| Page directory | 0x211000 | 0x411000 |
| Task frame at virtual 0x1000000 | 0x220000 | 0x42f000 |
| Cooperative scheduler | Arithmetic, then stream | Stream, then arithmetic |
| Serial | Holding register ready | Transmitter empty |
| IDE driver | Single-sector commands, 16-bit PIO | Combine adjacent sectors, split at wrap, 32-bit PIO |

The outgoing coordinator verifies the new image, publishes a tag last
and jumps directly to the entry point in the other region. The successor
takes a new stack, installs its page tables, checks the frame and restores
the two tasks and logical disk cursor. It clears its inbox and all 524,288
bytes of the former slot, including code, stack, allocator, page tables
and task state. The guest reads the zeros back. A separate observer reads
the entire region through QEMU's monitor before issuing the next request.

The images at 8 and 9 MiB are reusable code templates. The VM, processor,
firmware setup, serial endpoint, IDE controller, disk and external peer
persist. Slot erasure says nothing about residual registers, device buffers,
caches or memory outside that slot. There is no claim of secure erasure.

## Observations

A generation ends after both tasks run, all data commands complete,
the disk is flushed and the written words are read back. Two steady runs
and four valid switching runs agree on every row of the
[101-row report](results.csv), on every byte of the disk after each
row and on the final sum **500,500** after **4,003** instructions.
Each valid switching run includes 100 successful owner changes.
The steady runs use the corresponding kernel with switching compiled out.

| Boot | Handed-off state | Accepted switches | Data writes / reads | Outcome |
| --- | --- | ---: | ---: | --- |
| a | none | 0 | 159 / 159 | reference |
| b | none | 0 | 110 / 110 | identical |
| ab | full, A starts | 100 | 132 / 132 | identical |
| ba | full, B starts | 100 | 137 / 137 | identical |
| shortab | compact, A starts | 100 | 132 / 132 | identical |
| shortba | compact, B starts | 100 | 137 / 137 | identical |
| fault | full, damaged check word | 0 | 1 / 1 | stopped before B executed a request |
| wrongword | compact, altered stream | 100 | 132 / 132 | reports 2–101 differ |
| wrongcursor | compact, altered position | 100 | 129 / 129 | reports 2–101 differ |

Command totals come from the guest and exclude flushes. Each full run
wrote and read 159 sectors, **81,408 bytes each way**. The Go peer
queries QEMU's cumulative read and write counters on both sides of each
request and checks the differences. The rejection test exits too early
for the second counter sample, so it checks the rejection line, exit
code and exact disk contents. The [recorded output](results.txt)
includes the image and final disk digests for each boot.

### Why the final sum would be misleading

Both altered payloads have a valid check word. In one, the sender flips
the high bit of the stream after request 1. In the other it substitutes
logical sector 2 for 1. The actual first write remains unchanged. The
peer checks the precise divergent history predicted for each control.

| After request 2 | Arithmetic sum | Stream (hex) | First sector | Next sector |
| --- | ---: | --- | ---: | ---: |
| Reference | 19,810 | 67e8760c | 1 | 2 |
| Altered stream | 19,810 | 67e8761c | 1 | 2 |
| Altered position | 19,810 | 67e8760c | 2 | 3 |

Both controls still halt with 500,500. Both leave different disks.
In contrast, all valid compact switches can discard the previous command
bit because no later command or required report reads that bit. This
difference is the point of [the equivalence proof](../equivalence/).

## What the message carries

[The common transition](../equivalence/model.rs) advances the sum task
by 40 instructions in each of the first 100 rounds and three in the last.
The stream task rotates its 32-bit word left five bits, then XORs the sum
of the request word and generation modulo 2³². The independent command
bit selects one or two sectors starting at the current logical position,
with wraparound. A data word in the sector depends on the updated
generation, both tasks, request, sector and word index. Each request
arrives over COM1 **after** the successor reports its generation, stream
and position. A polls the transmit holding register, B waits for the
transmitter to empty. Both are polled serial drivers.

| Frame | Fields in memory order | Physical size |
| --- | --- | ---: |
| Full | nine task words, cursor word, check word, tag | 48 bytes |
| Compact | generation and cursor in one word, stream word, check word, tag | 16 bytes |

The compact first word is `(g << 3) | cursor`. The two payload words
carry 42 meaningful bits and 22 zero padding bits. The check word is a
rotating XOR of the decoded fields, suitable for the injected fault
only. It provides no authentication. The tag is written last. These
measurements exclude the executable, reusable templates, existing disk,
processor state, I/O buffers and the rest of the VM.

The sum task is deterministic and independent of the request words.
At generation `g` from 1 through 100, it has completed `n = 10g`
additions and XORs, with the next subtraction still pending. Its PC
is 4, its step count is `40g`, r0 is `1001 − n`, r1 is 1 and r2 is
`n(2001 − n)/2`. A 101-entry table of prefix XORs, computed at build
time, supplies r3. The sender compares every reconstructed word with
live memory. The receiver needs no history of requests to rebuild the
arithmetic state. The full frame carries these registers directly.

The [capacity proof](../equivalence/Private.lean) counts
**3,345,779,523,584** possible pre-dispatch reports across the live cuts.
The minimum fixed width is therefore **42 bits** for one decoder without
other information about this history. If generation 7–100 is supplied,
the remaining width is 35 bits. This is a statement about all admissible
histories. A single fixed test sequence cannot establish the lower bound.
The receiver uses the same formula for either starting order.

The [generated module](rotor.rs) encodes the 16 possible raw driver
states into eight cursor values. It restores the canonical raw state
`2 × cursor`. The guest compares both generated transitions with the
[arithmetic reference](../equivalence/model.rs) on every request.
[CI](../.github/workflows/theseus-exchange.yml) compares the module byte
for byte with the [pinned compiler output](https://github.com/freecomputation/arbiter-synthesis/blob/8fa0070546a16fe6f91cab675b10acaf8e5b21c8/synthesis/generated/rotor.rs).
The compiler generated this device codec. The same pinned repository
supplies the [single-correction](protected.rs), [extended](extended.rs),
[phase](phase.rs), [side-bit](side.rs) and [separate-budget](split.rs)
modules. The [ranker](ready.rs), arithmetic
reconstruction, [mailbox transport](shield.rs), coordinators and drivers
are handwritten. The peer reconstructs the parity groups independently.

## Reproduction

Run from the repository root on Linux x86-64. Install Rust with rustup,
GNU binutils, Go 1.21 or newer, Make and QEMU system x86. The reference runner used
Ubuntu 24.04, QEMU 8.2.2 under TCG, Rust 1.100.1 and Go 1.26.11.

```sh
rustup target add i686-unknown-linux-gnu
make check-exchange
```

To keep the newly computed trace, use `sh exchange/run.sh /tmp/new-exchange.csv`
with an unused path. The [runner](run.sh) links each freestanding i686
build using [core.ld](core.ld). Rust contains a short x86 entry stub
and inline instructions for paging, I/O and transfer of control.
The i686 Linux target supplies core, with no guest Linux runtime.
The kernels issue direct IDE writes. **Use only the supplied disposable
QEMU configuration.** Each boot has 64 MiB RAM, one CPU, no NIC and
a new 1 MiB image filled with 0xa5. Only LBAs 8 through 15 are used
by the workload. The test never attaches a host block device.

[The Go peer](verify.go) drives a fixed sequence of request words and
command bits. It reads the guest's registers and physical memory with
QMP before each request. It checks instruction and stack location,
CR0 paging, CR3, CR4 page size extensions, the active 64 KiB image,
all identity mappings, the task alias, allocation bitmap, live words,
driver state, empty inbox and zeroed inactive slot. It independently
computes the task trace and a byte image of the entire disk. The
monitor never writes guest memory, requests a switch or restarts the VM.
The peer sends a final serial acknowledgement to permit a clean exit
after checking the last I/O. CSV numbers are decimal except the
input and stream words, which are hexadecimal.

### Limits and development record

The [first boot](https://github.com/freecomputation/theseus/actions/runs/53109382745)
failed the image comparison. The linker now reserves the full 64 KiB
in the loadable segment. A [subsequent build](https://github.com/freecomputation/theseus/actions/runs/53109504649)
needed an unavailable libc comparison routine. The sender now compares
reconstructed words to volatile loads. The [seven-boot trial](https://github.com/freecomputation/theseus/actions/runs/53109611506)
passed before the two altered-state controls were added. The
[nine-boot reference](https://github.com/freecomputation/theseus/actions/runs/53109797218)
and [independent rebuild](https://github.com/freecomputation/theseus/actions/runs/53109983381)
agree on the reports, command counts, control outcomes and disk digests.
Formatting the sources changed executable digests. The automated
comparison uses each build's own images and compares the recorded
observations across builds.

These tests cover cooperative boundaries with completed device operations.
They exclude preemption inside a driver, concurrent CPU ownership,
hardware resets, adversarial kernels, timing equivalence and arbitrary
operating systems. The [live TCP trials](../minimal-tcp/) and this
experiment use separate guests and contracts. The combined workload
here uses serial requests and an IDE disk.

[Research record for experiments 23–27](record.md) ·
[Verification runs](https://github.com/freecomputation/theseus/actions/workflows/theseus-exchange.yml)
