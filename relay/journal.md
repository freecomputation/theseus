# Experiment 43. Can the original journal disappear?

Free Computation · 1 January 2027 · [Research article](https://freecomputation.org/journal.html) · [Evidence](results43.txt) · [Audit](audit43.py)

## The question and its scope

[Experiment 42](replacement.md) kept the original SQLite journal while
replacing the process responsible for it. Here we ask two questions.

1. Can the first database, witness, controller and executing guest all
   go away and still have a successor produce the correct reports and
   output sectors?
2. Can we also erase every distinction between the possible histories
   before the handoff?

Our definition of continuity for these trials requires the same ordered
101 reports, the correct final modeled 1 MiB disk and no duplicate
committed request. We check the observable task at request boundaries.
The tests permit pauses. They do not require that a CPU is always
executing, that old RAM is copied, or that a specific process identity
persists. The [workload and message format](README.md) are unchanged.

## A bound that distinguishes these questions

Write xᵢ for a 32-bit input and bᵢ for its command bit. Let s₀ = c₀ = 0.
The two fields visible in every report obey

    sᵢ = rotl₃₂(sᵢ₋₁, 5) XOR ((xᵢ + i − 1) mod 2³²)
    cᵢ = (cᵢ₋₁ + 1 + bᵢ) mod 8.

The arithmetic task follows a fixed schedule independently of these
inputs. Fix a cut k, with 1 ≤ k ≤ 100. Assume arbitrary independent
requests before the cut. Static code, the cut and the future inputs
are known. Past inputs are unavailable except through retained evidence.

**Future reports.** Hold all commands and all inputs except the first
word fixed. Every one of the 2³² first words yields a different s₁.
For a fixed next input, rotation and XOR with a constant are bijections.
More precisely, two runs differing by Δ in their first word satisfy

    sᵢ XOR s′ᵢ = rotl₃₂(Δ, 5(i − 1)).

This follows by cancellation of the common XOR term, then induction.
No nonzero difference can disappear under a common suffix. Even the
next report requires the successor to distinguish at least 2³² cases.
If every trace of the prefix vanished, the successor would receive
identical evidence for different required replies, a contradiction.

For the complete future report sequence, there are exactly
2³² min(k+1,8) possibilities at a known cut. The cursor has min(k+1,8)
reachable values because the count of extra advances ranges from 0
to k. Each cursor is independent of the stream. A common next request
permutes both fields, so every pair is distinguishable. Conversely k,
sₖ and cₖ determine every later report. This result excludes reads of
past sectors and historical queries. The model and the known cut matter.

**Full history.** The report sequence permits exact inversion. Given
successive reports, subtract the known rotation by XOR, then subtract
i−1 modulo 2³² to recover xᵢ. The cursor increment modulo eight is one
or two and recovers bᵢ. Thus at a fixed cut there are exactly 2^(33k)
possible ordered report histories. A fixed-length record supporting
exact reconstruction of the entire past without other evidence needs
at least **33k bits**. Recording the original input pairs attains this
bound by deterministic replay from the known initial state, including
the output sectors. This counts information, excluding authorization,
integrity, indexing, transaction metadata and the time to replay.
It is not a size claim for our implementation or for a restricted
benchmark whose inputs are already known.

**A separating example.** Use zero command bits and the first two
input words (x, 0) in one run and (x XOR 1, 32) in the other. The
first streams differ by one. At the second request the rotated
difference is 32. The two addends are 1 and 33, whose XOR is 32.
The stream differences cancel exactly. Both cursors are two, so
reports agree from request two onward for every common suffix. The
first two sectors can still differ until overwritten. The tested
suffix overwrites all eight sectors, leaving identical final disks.
The first report remains different in the two journals. Future reports
and final disk equality alone therefore cannot prove full historical
continuity. This is a direct consequence of this task's transition
rules, with no claim of priority for general state distinguishability.

## How the journal moves

The [journal protocol](journal.py) assumes private reserved paths and
one serialized, trusted mover. At each cut the guest releases its task.
Application requests pause until the mover returns. A positive epoch e
identifies the current witness. Zero denotes a new database. Negative
epochs are sealed and reject both witness claims and appends.

1. Under a SQLite writer transaction the mover changes e to −e. A
   previously acquired witness is challenged with the correct next
   proposal. It must refuse. A fresh claim on the sealed journal must
   also fail. All handles to the retiring file close before removal.
2. The mover inserts the ordered reports and modeled sectors into a
   newly initialized database on the other filesystem. It sets the
   sealed value −e in the same transaction. A private scratch path
   hides incomplete copies. After commit, rename publishes the sealed
   file within its own filesystem.
3. Check SQLite integrity, all logical records and the epoch before
   committing e+1 on the destination. Remove the source file. A new
   witness claims e+2, refuses the already committed request, and
   provides the latest guest payload. The next guest reconstructs the
   report before taking further work.

**Safety invariant.** For committed prefix k, denote the reports
and modeled sectors by P(k). At a move the source is writable with
P(k), then sealed with P(k). The destination first becomes eligible
only with the identical P(k) and after the source has been sealed.
No transition unseals the source. Either zero or one published
journal is eligible. While neither is eligible there is a pause.
A crash before sealing leaves the initial transaction rolled back.
A crash with only scratch work leaves the sealed source authoritative
for reconstruction. If the destination exists, compare against the
sealed source and finish activation or recognize an already committed
activation. Once the source is gone only an intact destination with
the expected advanced epoch satisfies the completion check. No
application append occurs until completion. Applying the append
invariant of Experiment 42 between moves proves prefix safety by
induction, assuming SQLite atomicity, reliable filesystems, correctly
reserved paths, trusted code and the stated serialization.

A pending move is recovered using its two paths and expected epoch.
The protocol has no permanent third database. The local controller
retains these parameters. It does not solve concurrent independent
movers, an adversarial rollback, loss of both devices, or a power cut
during filesystem metadata writes. Unlinking a file means retiring the
application's copy. It is not physical media sanitization.

## Measurements

[Recorded run](https://github.com/freecomputation/theseus/actions/runs/53216081845)
on 1 January 2027, QEMU 8.2.2 TCG, one vCPU, 384 MiB per guest.
Both Theseus and Linux 6.8.0-163-generic booted in each of three jobs.
[All results](results43.txt) cover 88 complete executions of 101 requests
each, or **8,888 committed reports**. Counts below describe one run of
the suite. Replays are not added to the totals.

### Same controller, different filesystem

The [local runner](migrate.py) required different filesystem device IDs
for its temporary directory and /dev/shm. The latter is memory-backed.
These are distinct filesystems on one host, with no claim of independent
physical disks or persistent survival across power loss. Every move
also changed the witness and alternating guest. In six planned runs,
three workloads ran in each starting order. Eight additional runs used
the edge workload with two writes per request, starting on Theseus.
Each of those eight killed a separate mover process with SIGKILL at
the specified point at every boundary 1 through 100.

| Interruption point | Count | State recovered |
| --- | ---: | --- |
| Before source seal commits | 100 | Source epoch e |
| After seal | 100 | Sealed source |
| After inserting reports, before copying sectors | 100 | Sealed source, discard scratch |
| After scratch transaction commits | 100 | Rebuild from sealed source |
| After publishing the sealed destination | 100 | Verify before activation |
| Before activation commits | 100 | Destination still sealed |
| After activation commits | 100 | New epoch, remove old source |
| After unlinking source | 100 | Destination alone |

All **1,400 journal moves** succeeded, 600 planned and 800 interrupted.
The driver verified source removal and compared the complete prefix
and all writable sectors at every move. It rejected 1,400 retired
writer proposals, 1,400 attempts to claim sealed sources and 1,400
duplicate requests on new witnesses. The eight additional controls
covered wrong source epoch, wrong transfer label, truncation, appended
data, duplicate restore into an occupied path, and modified reports,
sectors or destination epoch. A scratch database is private and never
receives clients. Test barriers cover process loss at specified points,
not arbitrary crash timing inside every filesystem operation.

### Separate controller, runner and guest

The [departure and arrival jobs](../.github/workflows/journal.yml)
run sequentially. [Departure](voyage.py) stops each worker, seals
the journal, exports logical records to JSON, checks the file digest
and unlinks the original database. Both QEMU processes exit and
the source database directory is checked empty before the source job
finishes. The successor starts on a separate runner and checks a
different Linux boot ID via its digest. It rebuilds the guest binaries,
boots new VMs, checks the transfer, inserts the records into a new
SQLite database and removes the local transport file. A new worker
claims authority. The other OS receives the last seven-byte payload
and must reproduce the complete latest report before taking the suffix.
The original database pages, witness process, controller process and
guest RAM are not reused. The oracle executes after live continuation
for each arrival case.

| Workload | Reports before transfer | New requests | JSON bytes per direction |
| --- | ---: | ---: | ---: |
| Reference | 1 | 100 | 1,186 |
| Edge inputs | 50 | 51 | 13,887 |
| Mixed inputs | 100 | 1 | 19,487 |

These six runs matched the Experiment 41 outputs. Sizes exclude
the manifest, pipeline overhead and verification logs. Payloads include
a version, tag, old epoch, all committed reports and the written sectors
in hexadecimal. The seven guest bytes alone are insufficient for this
journal contract.

The other 68 runs used a fresh 32-bit value from the departing runner
in each direction. The successor received records after two requests,
then issued the same 99-request mixed suffix. For each direction the
base run, 32 single-bit changes and one cancellation produced 34
distinct full report sequences. Each single-bit change followed
the rotation formula through all 101 reports. In the cancellation
pair, reports 2–101 and the final disk were identical.

For example, in the recorded Theseus-to-Linux direction, first words
0xd7022149 and 0xd7022148 with second word zero ended at streams
0x87bd71e3 and 0x87ad71e3. The XOR is 0x00100000, precisely bit 20
after 500 rotation positions. Changing the second word of the latter
case to 32 restored the first final stream and disk, while the ordered
trace digest remained different. Random inputs are logged for audit.
They are not secrets. The receiving job downloads only the transfer
bundle, not the separate seed log.

**Boundary of the result.** The source and destination are distinct
OS boots. Physical machine identity is unknown. The trusted workflow
orders jobs and delivers one bundle to one successor. The artifact
service retains a transport copy temporarily. Digests detect accidental
changes under a trusted manifest. A malicious provider or replay into
two independent blank destinations is outside this protocol. Cross-job
delivery is a planned handoff with a pause. Loss between deletion and
upload could prevent progress. The local 800 interruptions do not test
that interval. Common code, task semantics, future inputs, the transfer
and trust in the orchestrator survive. No arbitrary process migration,
zero downtime, general distributed consensus or independence from all
external state follows.

## Checking the evidence

From the Theseus root run with Python 3.11 or later, assertions enabled.

```sh
python3 relay/audit.py
python3 relay/audit42.py
python3 relay/audit43.py
```

The [offline checker](audit43.py) uses the [independent replay](oracle.py),
the original CSV, the two recorded inputs and the workload definitions.
It requires the complete matrix exactly once, recomputes report and disk
digests, reconstructs the six standard exports, and checks all difference
and cancellation cases. It cannot independently attest to VM boots or
process deaths. The workflow logs supply that evidence.

The [Journal replacement workflow](../.github/workflows/journal.yml)
builds the guests on Ubuntu 24.04. Its local job uses the same build as
[Experiment 42](replacement.md#reproduction). Run the following after
building and setting the guest directory. Use disposable, empty paths.

```sh
python3 -u relay/migrate.py "$tmp/guests" > local.txt
python3 -u relay/voyage.py depart "$tmp/guests" "$tmp/transfer" > depart.txt
```

On a separate Linux boot with its own guest build, transfer the bundle
into a fresh directory at the corresponding path and run the arrival
command. Collect the three logs for the combined audit.

```sh
python3 -u relay/voyage.py arrive "$tmp/guests" "$tmp/transfer" > arrive.txt
python3 relay/audit43.py local.txt depart.txt arrive.txt
```

E43 rows list injection, workload, order, moves, deaths, retired
probes, refused duplicates and both digests. DEPART rows give tag,
cut, byte length and bundle entry digest. ARRIVE gives tag, cut,
suffix length and both final digests. VARY gives order, index,
first input, final stream, report digest and disk digest. Index
zero is the base, 1–32 flip the associated low-to-high bit, and
33 cancels the first-bit change. T denotes Theseus and L Linux.

[Next · Experiments 44 and 45. Can the successor hand off again?](../continuity/)
