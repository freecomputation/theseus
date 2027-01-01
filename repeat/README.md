# Experiment 21 · Repeated processor ownership

Free Computation · 1 January 2027

Can Theseus reopen a computation for the next processor while a claim
for earlier work is still in flight?

**Yes, for the two-processor protocol tested here.** Eight QEMU boots
produced 800 committed slices. Every slice matched the reference state.
Each delayed trial rejected 99 obsolete attempts while a newer
generation was open. A control that reused the same label after
two publications accepted an obsolete attempt in two of six orderings.

[First run](https://github.com/freecomputation/theseus/actions/runs/53104285271) ·
[Replication](https://github.com/freecomputation/theseus/actions/runs/53104631783) ·
[Rust gate](owner.rs) · [Guest](guest.rs) · [Independent verifier](verify.go)

## Observations

Each cell under a run gives CPU 0 wins / CPU 1 wins, then changes of
owner between consecutive slices. There are 99 such boundaries per
boot. Each link opens the full guest trace.

| Trial | First run | Replication | Obsolete attempts denied while open, per run |
| --- | --- | --- | ---: |
| Alternate | [50 / 50, 99](results/alternate.log) | [50 / 50, 99](replicate/alternate.log) | 0 |
| Withhold CPU 1 | [100 / 0, 0](results/missing.log) | [100 / 0, 0](replicate/missing.log) | 0 |
| Delay CPU 1 | [50 / 50, 99](results/delayed.log) | [50 / 50, 99](replicate/delayed.log) | 99 |
| Race | [50 / 50, 98](results/race.log) | [50 / 50, 99](replicate/race.log) | 0 |

All eight guests halted the computation at step 4,003 with PC 6 and
registers `[0, 1, 500500, 207088]`. All returned QEMU debug-exit
status 33. Every boot also rejected two probes after the gate stopped.
That gives 198 obsolete attempts rejected during open generations and
16 after termination. These counts exclude ordinary race losses.
The race schedule changed between runs. The equal division
of work in those two captures carries no fairness guarantee.

### What the experiment changes

[Experiment 20](../fence/) opened a claim once after Linux halted.
Experiment 21 isolates what happens when the gate opens again. It boots
two processors directly into the Rust fixture using the
[existing startup code](../rejoin/boot.S). CPU 0 runs the seven-instruction
CCM sum program to steps 777 and 1,554. The gate then controls
the remaining 2,449 instructions in 49 slices of 25 and 51 slices of 24.

* **Alternate.** CPU 1 takes the first slice. The designated processor
  changes on every publication.
* **Withhold.** CPU 1 starts and parks without making a claim. CPU 0 runs
  all slices. This tests an absent contender after startup.
* **Delay.** Both CPUs capture the same ticket. CPU 0 wins each even
  generation. CPU 1 tries the old ticket before anyone can claim the new
  generation, then takes the odd slice with a fresh ticket. It also
  retries ticket 0 on generations 3, 5, …, 99. These are 50 carried
  attempts and 49 extra replays of one ticket.
* **Race.** Both processors capture each ticket before either can attempt
  the claim. Either may win. Each winner must publish before the next
  round.

The delayed schedule makes the key test unambiguous. The winner opens
the next generation before updating the mailbox. CPU 1 waits for that
update, probes, then joins the next rendezvous. CPU 0 needs CPU 1 at that
rendezvous before a fresh claim can run. A rejection here cannot be
explained by another processor already holding the new slice.

## Why the gate works

A trusted sender gives each contender a ticket for generation `g`. A
delayed contender must retain that exact ticket. One 32-bit atomic word
holds a 30-bit generation and a two-bit phase. A claim uses
an atomic compare-and-exchange from `OPEN(g)` to `OWNED(g, cpu)`. Only its winner
enters the work closure. The winner completes the payload update before
publishing `OPEN(g+1)` or `STOP`. The gate uses sequentially consistent
atomic operations.

**Safety argument.** The first successful claim removes `OPEN(g)`.
All other claims for that label then fail because only the winner can
publish, and publication strictly increases the label or stops. By
induction no label can authorize two work closures. At the last available
label a request for more work returns `Exhausted` and stops. Neither a
failed claim nor a timeout gives permission to update the payload.
A winner that stalls can block progress. This is an at-most-once
argument. The eight completed traces additionally show one successful
update for every scheduled slice in these runs.

**Connection to [arbiter-synthesis](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/retention.md).**
Consider two reachable histories with generations `i < j` open.
The same attempt with ticket `i` must succeed in the first and fail in
the second. That one observable reply distinguishes the histories.
An implementation that merges the two histories cannot satisfy both
requirements. An old ticket need never win again, yet the machine must
still know enough to recognize it.

For a controller exposing claim success or denial across **M** distinct
openings with arbitrary delays, these openings require at least **M**
distinguishable states. A terminal state denying every issued ticket
adds one more. This gives a lower bound of seven bits for 100 openings
and a terminal state, or 31 bits for the full 2³⁰ openings and a
terminal state. This bound counts information available to the decision,
wherever stored. The implementation uses 32 bits for the gate alone.
Tickets, the harness, the mailbox and the computation use additional
storage. No minimum for the whole system follows. A protocol that
provably drains all stale messages before reuse has different assumptions.

## Controls

The [Rust host tests](replicate/host-tests.log) enumerate all six orders
of three attempts at each of two openings. The contenders are an old CPU 1
ticket from generation 0, a fresh CPU 1 ticket and a fresh CPU 0 ticket.
The two weakened controls mask the generation in both the stored word
and the ticket. The first successful claim closes the gate.
The 36 cases describe possible orderings without assigning probabilities.

| Current opening | No generation | One bit | Full tag |
| --- | ---: | ---: | ---: |
| 1, obsolete wins | 2 / 6 | 0 / 6 | 0 / 6 |
| 2, obsolete wins | 2 / 6 | 2 / 6 | 0 / 6 |

A single winner alone is insufficient. In the two failing orders at
generation 2 the obsolete ticket arrives first and the one-bit label
has returned to zero. The old ticket wins the new work.

The host tests also run 100 two-thread races, each with one commit.
They place the gate directly at the exhaustion boundary, try invalid
tickets and interrupt a winner. The recorded panic is intentional.
The test catches it and checks that the gate remains closed.
The exhaustion check skips directly to the last two labels.

## Checking the evidence

The [Go checker](verify.go) calculates each register, program counter,
halt flag and step count independently of the guest's instruction loop.
After `n` additions the sum is `n(2001−n)/2`. Register 3 accumulates the
XOR of the sums folded so far. The checker accounts for partially
completed iterations. It also checks the program, nonce, checksum and
48 execution bytes at all nine checkpoints in the [three prior
captures](../fence/results/). The new guests calculate their own state
from step zero.

Each trace starts with the mode and two seeds. A `slice` line contains
generation, CPU, step, PC, halted flag and four registers. A `late` line
groups the delayed probes for one transition. The `pass` line records
both win counts, explicit denials and final state. In the delayed case,
50 grouped lines correspond to 99 live denials. The two terminal probes
bring the reported total to 101. A denied probe that entered the work
closure would fail the guest immediately.

The verifier independently deletes, duplicates and changes the final
digit of each line. It rejected all 1,398 edits per series, 2,796 checks
in total. Identical deterministic captures repeat some edits. The
[SHA-256 manifest](SHA256SUMS) fixes the archived bytes. It also covers
the host test excerpt. The four replication traces match the hashes
printed directly by the VM runner.

## Reproduction

From the repository root, use Rust 2021 edition tooling, Go 1.23 or
later and Make. The archive check needs neither QEMU nor sibling
repositories.

```sh
sha256sum -c repeat/SHA256SUMS
make check-repeat
```

For four new boots on Linux amd64, install GNU binutils, GNU coreutils,
QEMU for x86 and Rust with rust-lld. Use a fresh output directory.

```sh
rustup target add i686-unknown-linux-gnu
out=$(mktemp -d)
make repeat-vm RUN="$out"
go run repeat/verify.go "$out/repeat"
```

The [runner](run.sh) checks exit status and verifies each series before
returning. The last command repeats verification without starting a VM.
The [workflow](../.github/workflows/theseus-repeat.yml) replays the
archives on relevant pushes. A manual run also boots the four guests.

The two series ran on GitHub-hosted Ubuntu 24.04 with Rust 1.100.1,
QEMU 8.2.2, multithreaded TCG, two virtual CPUs and 320 MiB RAM. The
replication used Go 1.26.11. The first series ran at
[3d4eb22](https://github.com/freecomputation/theseus/commit/3d4eb22d8c848f350672da3e029be4c5f7fb4f17)
and the second at
[d1601eb](https://github.com/freecomputation/theseus/commit/d1601eb71278da61e3e1e9b1e88fb1c45b0e2ea8).
The logs preserve the guest debug console between the runner's begin
and end markers, with CI timestamps removed.

## Scope

The fixture assumes coherent atomics, trusted ticket delivery and one
gate per boot. It cannot distinguish a stale worker that replaces its
old ticket with a fresh one. Processor identities and denials are
guest reports. The independent checker validates the trace and
arithmetic without observing the actual atomic instructions. The
runs cover one CCM program and two emulated processors. They leave
Linux retirement, physical startup failures, active I/O, TCP continuity,
general kernel replacement and physical hardware outside this experiment.
The downloadable ISO is unchanged.
