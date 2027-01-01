# Experiment 42. Replacing the witness

Free Computation · 1 January 2027 · [Research article](https://freecomputation.org/witness.html) · [Trial record](results42.txt) · [QEMU workflow](../.github/workflows/witness.yml)

[Experiment 41](README.md) switched between a Rust task in the Theseus
kernel and a C implementation running as Linux PID 1. An external witness
checked replies, decided which ones to commit and updated a modeled disk.
Here the process doing that work is itself replaced. The question is
whether a fresh process can make the same next decision, even when the
previous one dies before reporting what it did.

## What survives

The two QEMU guests remain booted throughout the suite. The trusted
client and test driver keep their input sequence, pipes to the VMs and
ability to start workers. Each [worker](worker.py) is a new Python
interpreter with a separate address space and SQLite connection. No fork
snapshot of a working witness or in-memory state transfer is used.
The worker receives the database path, an optional test stop point and
the expected predecessor epoch. It reconstructs its task state from the
last durable report. It validates proposed replies using the current
trusted input. The independent oracle never supplies recovery state.
It generates expected values for comparisons and for probes of retired
processes. The guests receive the same reset or seven-byte installation
payload as before.

All workers run the same [witness code](witness.py) on one trusted host.
SQLite retains the full committed reports, the output sectors and one
integer epoch. The host, database file, operating system, controller,
input source and storage semantics remain trusted. There is one logical
writer at a time. Replacing a process does not eliminate the witness
role, provide independent replicas or establish a seven-byte minimum
for the witness. The modeled 1 MiB disk has eight writable 512-byte
sectors at LBAs 8 through 15. All other bytes are fixed at 0xa5.

## Two transactions

1. **Claim.** A candidate opens the database, possibly before its
   predecessor finishes. It takes the SQLite writer lock with
   `BEGIN IMMEDIATE`, checks the expected epoch, reloads the last report
   and advances the epoch in the same transaction. A mismatch rejects
   the claim. The worker attempts this once. Subsequent proposals cannot
   choose or refresh its token. The older guest-only runner still has
   an unconditional claim operation for its serialized controller.
2. **Append.** Under the same writer lock the witness checks its epoch,
   the next request number and the complete expected report. It writes
   the event and one or two sectors in one transaction. Only after the
   transaction commits may the worker acknowledge success.

The old constructor read the last report when opening the database.
That alone would leave a standby one step behind if the old owner
committed between open and claim. The planned test opens a standby
at generation i−1, commits i, then asks the standby to claim. Reloading
under the lock closes this gap. The epoch check also prevents a stale
owner from committing even a mathematically correct next result.

## Safety argument

Fix the trusted input sequence. Let R(k) be the first k canonical reports
and D(k) their sequential disk image. At each transaction boundary the
database must contain (e, R(k), D(k)) for some epoch e and prefix k.

The empty database satisfies this at k = 0. A successful claim changes
only e and loads the state after k. Two claimants expecting the same e
cannot both win because the first committed increment makes the other
comparison false. An append ordered before a claim is visible to its
successor. An old append ordered after it fails the epoch comparison.
A rejected append changes nothing. A valid append computes precisely
report k+1 and updates its sectors together, extending the invariant by
one. A killed transaction leaves the preceding or following complete
state under the assumed SQLite atomicity. Reading k resolves a missing
request acknowledgement. Reading e resolves a missing grant
acknowledgement. This proves prefix safety by induction for the
serialized protocol with correct workers and trusted storage.

A retry can execute the task again. Only the modeled transaction has a
single committed effect. Progress requires a surviving controller,
an available database, working guests and eventually a worker that can
complete its transaction. No bound on interruption time follows.

## Fault schedule and measurements

The [runner](replace.py) blocks a worker at a named pipe barrier and
sends SIGKILL, then waits for termination. The barrier lets the test
select a point precisely. It is outside the protocol acknowledgements.
The controller checks recovery against an independent [input replay](oracle.py)
after each loss and after each request. It compares every event in order,
all writable bytes, and the epoch. At completion it checks SQLite integrity,
the report digest and the complete disk digest against the replay.

| Schedule | Runs | Injection points per run | Outcome checked |
| --- | ---: | ---: | --- |
| Planned change | 8 | 100 | Fresh worker sees the latest commit |
| After event insertion | 1 | 101 | Roll back and retry |
| After first sector write | 1 | 101 | Roll back and retry |
| After second sector write | 1 | 101 | Roll back and retry |
| After commit before reply | 1 | 101 | Refuse duplicate |
| During grant before commit | 1 | 100 | Prior epoch survives |
| After grant before reply | 1 | 100 | New epoch survives |

The planned runs hold Theseus alone and Linux alone on the reference
workload, then alternate in both starting orders for reference, edge and
mixed inputs. Each of the eight runs submits two candidates with the
same expected epoch at boundaries 1, 49 and 100. The harness sends both
requests before reading either result. It requires exactly one winner
without assuming simultaneous scheduling. The four request interruption
runs alternate starting with Theseus and use two writes on every request.
The two grant interruption runs alternate starting with Linux on mixed
inputs. In each of these runs a third process takes over after the
candidate dies. A failed candidate can therefore consume an epoch
without ever handling a request.

## Results

[All 14 runs passed in QEMU](https://github.com/freecomputation/theseus/actions/runs/53214800583)
on the same pair of guests. All 1,414 committed reports and the resulting
disks agreed with the independently computed values. The final digests
also matched [Experiment 41](results.txt). There were 1,200 guest changes,
800 planned witness changes and 604 forced process deaths. Of the latter,
404 hit an active worker and 200 hit its intended successor.

Counting committed epoch increments after the initial claim gives
800 + 404 + 100 + 200 = **1,504**. This includes 100 grants to workers
killed before acknowledging their grant. At the last request a recovered
worker can verify completion without further execution. None of the
1,000 valid next proposals offered to retired incumbents committed.
Each of the 24 two-candidate contests produced one winner. The 303
uncommitted requests were executed again and the 101 already committed
duplicates were refused.

The [record](results42.txt) uses T for Theseus and L for Linux. A pair
indicates alternating execution beginning with the first letter.
Retired probes count only valid next proposals. Separate malformed or
out-of-sequence controls are excluded. These are repeated interventions
in 14 deterministic executions. They are not independent estimates of
a failure probability. The tests stop at instrumented boundaries, never
inside SQLite's underlying disk synchronization calls.

## Reproduction

From the repository root on Ubuntu 24.04 with Python 3, Rust via rustup,
GCC, static libc, cpio and QEMU x86 installed, refresh the package index
and use an unprivileged working directory. The build downloads and
unpacks Ubuntu's generic kernel package. The package version can vary.

```sh
set -eo pipefail
rustup target add i686-unknown-linux-gnu
tmp=$(mktemp -d)
sh relay/build.sh "$tmp/guests"
python3 relay/audit.py
python3 -u relay/replace.py "$tmp/guests" | tee "$tmp/live"
python3 relay/audit42.py "$tmp/live"
python3 relay/audit42.py
diff -u <(grep '^E42 ' relay/results42.txt) <(grep '^E42 ' "$tmp/live")
```

Use Bash and keep Python assertions enabled. For an offline check
run just the two audit scripts without arguments. The [matrix audit](audit42.py)
checks the recorded case counts and both digests against the previous
experiment. Only the live suite exercises the actual process deaths,
guest serial protocols and database recovery.

[Next · Experiment 43. Can the original journal disappear?](journal.md)
