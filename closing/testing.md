# Experiment 49 · Reproducibility and failure record

[Closing report](README.md) · [Proof](criterion.md) · [Archived run](https://github.com/freecomputation/theseus/actions/runs/53234114118) · [Repeat with independent audit](https://github.com/freecomputation/theseus/actions/runs/53234645063) · [Workflow](../.github/workflows/closing.yml)

## Contract under test

The service starts at READY. One client submits immutable requests numbered 1 through 101, at most one outstanding. Each includes an arbitrary 32-bit unsigned word x and command bit b. A successful request changes the [Full state](../future/proof.md) and toggles the visible device bit d if x is odd. The device **is a field of the same authoritative record**. No independent external actuator is driven.

The service must report committed status even without a new input. Status is READY and zero at startup, then the last full report and d. The report gives generation, instruction count, program counter, halt, four registers, stream and cursor. A retry of the current positive ID returns that status without a new effect. Older IDs and gaps are refused. After 101 the last receipt remains readable. A client must keep the immutable pending input if it wants to retry before commit. The receiver cannot reconstruct an arbitrary uncommitted request from a committed record.

We allow pauses, trusted producers, correct serial frames, eventual delivery and a sufficiently long period without faults. A losing writer may read the winner's status. We check one **committed transition** per ID. Physical execution, retry traffic and replies sent over an unreliable network are different counts.

## Record and commit rule

The [codec and publisher](record.py) use one unsigned big-endian six-byte record. Zero denotes startup. At generation g from 1 through 101 compute

    offset(g) = sum over 1 <= i < g of min(i+1, 8) * 2^32
    rank = offset(g) + ((cursor - g) mod 8) * 2^32 + stream
    record = 2 * (rank + 1) + d

This is the Full rank with a device bit and a reserved initial value. The terminal rank is computed from the final report because the guest retires at halt. Code 1, wrong sizes, ranks beyond generation 101 and impossible first-step device values are rejected. Five high bits of the six-byte representation are unused. The [active count](criterion.md) is 1,556 × 2³². Adding the initial state and 16 × 2³² terminal states gives 6,751,688,589,313 classes. All are distinguished by immediate status. The same 43 bits cover the extended set.

The Linux supervisor opens a local store directory and takes an exclusive advisory lock on that directory, whose inode stays fixed during each competition. It accepts a transition only from the current six bytes to a candidate at the next generation. It stages the candidate in the same directory, flushes and syncs the file, replaces the head by rename, then syncs the directory before returning. A single generation never recurs in a run. A stale predecessor cannot win after any successful advance. No independent writer epoch is needed under these assumptions.

The visible transition occurs at replacement of the head. A reader opens one complete generation. Writers must all use this rule and the same directory. Each store move in the test happens after the active writer has exited. No lock bridges two stores. See the Linux manuals for [flock](https://man7.org/linux/man-pages/man2/flock.2.html), [rename](https://man7.org/linux/man-pages/man2/rename.2.html) and [fsync](https://man7.org/linux/man-pages/man2/fsync.2.html). A process death leaves the host kernel and its cache running. No power failure, storage loss or filesystem corruption was injected.

## QEMU trials

The [driver](run.py) uses the [Experiment 48 Rust and C guests](../future/README.md) built by the [same script](../future/build.sh). The recorded run at revision [ecdbf54](https://github.com/freecomputation/theseus/commit/ecdbf547d648bfb9d9702fea2be05146b11862e5) used Ubuntu 24.04, QEMU 8.2.2 TCG, Rust 1.100.1, GCC 13.3.0, Python 3.12.3 and guest Linux 6.8.0-163-generic. The [launcher](../relay/vm.py) gives each guest 384 MiB RAM, one virtual CPU, serial I/O and no data disk, network or host mount. T denotes Theseus and L denotes Linux.

The application-level payload across a store replacement is six bytes. Guest serial commands still include opcodes, the fixed Full profile, padded ranks, requests and replies. The client, test supervisor and verifier are outside the store and retain their own information.

| Fault in the publishing process | Paired | Fresh boots | Record recovered | Retry |
|---|---:|---:|---|---|
| After syncing the staging file, before rename | 202 | 6 | Predecessor | Commit once |
| Just after rename, before directory sync | 202 | 6 | Successor | Read receipt |
| After directory sync, before reply | 202 | 6 | Successor | Read receipt |

* **606 paired trials.** For each request 1–101, both source kernels and all three fault points, a separate publishing process sends SIGKILL to itself at the selected line. The driver checks the signal exit code and that no acknowledgment arrived. It reads only the head, discards the application directory including any stage file, provisions another directory and starts a separate status process with only the path. It checks the status before supplying a retry. The receiving VM rejects a step before installation. The driver also tests an additional duplicate, a stale ID, a gap and one following request or refusal at halt. Each case starts from the correct predecessor for that position in the seed-48001 stream. The paired trial VMs stay booted.
* **18 fresh trials.** Repeat the matrix at requests 1, 67 and 101. A reference prefix supplies the starting checkpoint. The source VM exits after the publisher dies and before the destination VM is created. These 36 boots cover startup, an interior point and the final receipt. At halt the supervisor answers from the receipt and the new VM performs no further task step.
* **101 races.** Both guests independently propose the same next transition. Two publisher processes wait at a start barrier, then contend on one store. One wins each time. In the archive, proposals from T won 65 times and L won 36. These are scheduling outcomes. An older proposal is retried on each of the last 100 rounds and must fail. This checks identical proposals from trusted workers, with no fairness or arbitrary concurrent-client guarantee.
* **90 distinguishing cases.** Two prefixes on both kernels give equal Full reports with opposite d. A chosen valid code and each of its 43 single-bit neighbors have different statuses. Each changed code was installed and advanced on both guests. The bit test illustrates sensitivity at one code point. Counting establishes optimality.

The archive has **815 trial records** in total. The failures, races and distinguishing cases are separate. We do not multiply these totals by the number of repetitions.

## Transfer without the sender's history

The [sender](blind.py) generates 12 random prefixes of lengths 2 through 100 and a partner for each prefix that preserves Full while reversing d. It shuffles the 24 runs. T and L alternate as sources. The application channel is the concatenation of their six-byte records, exactly 144 bytes. The sender also saves a separate verification trace.

A subsequent hosted job checks out the code and rebuilds both images. It downloads only the channel from the current run, reports status for each record before generating its random suffix, and executes to halt on the opposite implementation. A separate replay combines both traces and the channel after the fact. Each of the 12 pairs must agree on Full and disagree on d. The archived trace covers **1,086 prefix requests and 1,338 suffix requests**, a total of 24 × 101. Fresh schedules and race winners will vary.

The runner boundary removes any *required* live sender, shared application RAM, prefix log or seed. The service code and format are public. Job sequencing, an artifact service, ordering of fixed-size records, a verifier with separate evidence and the client all remain. The transfer test demonstrates sufficiency with cooperative software. It is neither a security isolation test nor proof of separate physical machines. The shuffled samples are tests of the general code. The lower bound applies to arbitrary allowed histories, independent of the sampling procedure.

## Counterexamples and checks

The [negative controls](controls.py) intentionally permit bypass in a temporary store. A direct write can roll back the head. Two uncoordinated stores can both accept the same transition. Flipping an in-range bit can silently change the result. Resubmitting a different payload with the current ID returns the cached answer. None of these hazards is prevented by the codec. They identify the assumptions that would need strengthening under a different threat or failure model.

The [finite model](model.py) enumerates a smaller workload, candidate observation sets and crash schedules with an independent counter. The [proof](criterion.md) gives the counts and distinguishes absent evidence from lack of control. An unreadable external effect with no duplicate suppression falls outside the positive construction.

## Replay the published run

Use a checkout of the repository root, Linux and Python 3.11 or later. No third-party Python packages are needed to run the experiments.

```sh
set -eu
python3 -B closing/model.py
python3 -B closing/controls.py
python3 -B closing/verify.py
```

[verify.py](verify.py) uses the [separate Experiment 48 transition](../future/audit.py) and reconstructs the intended exchanges without importing the publisher, driver or serial adapters. It checks all 815 trial rows, every returned status and the 24 traces from initial reset to halt. It requires a fabricated double win, missing trial, flipped channel bit and fabricated status to fail. The [workflow](../.github/workflows/closing.yml) compares replay output including decompressed checksums to the checked-in summaries, then independently checks the fresh artifacts in another job. A trace audit cannot itself prove a VM stopped or a process received a signal. For those checks inspect the driver and run logs.

### Archived evidence

* [Faults, races and separating cases](evidence/faults.jsonl.gz) · [Sender](evidence/source.jsonl.gz) · [Receiver](evidence/destination.jsonl.gz) · [Exact transferred bytes](evidence/heads.bin)
* [Replay and checksums](evidence/replay.txt) · [Finite model](evidence/model.txt) · [Negative controls](evidence/controls.txt)

Each gzip file expands to LF-delimited JSON arrays. Each serial exchange is a pair of command and response strings in the [Experiment 48 wire format](../future/testing.md) with profile 0. Heads in the JSON are twelve hexadecimal digits. The independent binary channel is in transmission order. Positions start at zero.

| Row tag | Remaining fields, in order |
|---|---|
| race | request ID, predecessor, T and L wire traces, proposed head, two outcomes |
| collision | guest, prefix trace, head, status |
| neighbor | guest, changed bit number, head, status, trace, next head |
| paired or cold | source, kill point, ID, old head, source trace, candidate, observed head, status, receiver trace, retry result, last head |
| send | position, source, pair index, head, trace |
| status | position, receiver, head, initial status |
| finish | position, receiver, terminal head, trace |

### Repeat the live tests

On an Ubuntu 24.04 test machine with GCC and rustup, use a fresh working directory. The default VM driver uses TCG. The build extracts a Linux package for QEMU and leaves the host boot configuration unchanged.

```sh
set -eu
rustup target add i686-unknown-linux-gnu
sudo apt-get update
sudo apt-get install -y --no-install-recommends qemu-system-x86 cpio
work=$(mktemp -d)
sh future/build.sh "$work/guests"
python3 -B -u closing/run.py "$work/guests" "$work/faults.jsonl"
python3 -B closing/blind.py send "$work/guests" "$work/source.jsonl" "$work/heads.bin"
python3 -B closing/blind.py receive "$work/guests" "$work/destination.jsonl" "$work/heads.bin"
python3 -B closing/verify.py "$work"
```

The local sequence uses one host. For the stronger separation use the workflow's send and receive jobs, or build the same revision independently on two hosts, pass only heads.bin to the second, then give both logs to the auditor. The receive job never downloads the current run's source log. Workflow artifacts and the archived directory are evidence, separate from the running application.

### Validation history

The [first run](https://github.com/freecomputation/theseus/actions/runs/53234114118) generated the archived QEMU data. A subsequent [integration run](https://github.com/freecomputation/theseus/actions/runs/53234457242) exposed a name collision between the historical relay verifier and the new closing verifier. The two new native jobs stopped at import. Those failed jobs supply no native evidence. [The fix](https://github.com/freecomputation/theseus/commit/ed4481b28353b9b19927827c30ac61ababb9f94c) confines the legacy driver's module path. An earlier local preflight also caught a mistaken input of 31 in the two-prefix example. The correct input is 32 because the second update adds one before XOR. The archived guests used the corrected value.

## Native execution and physical limits

At revision [ed4481b](https://github.com/freecomputation/theseus/commit/ed4481b28353b9b19927827c30ac61ababb9f94c), the [x86-64](https://github.com/freecomputation/theseus/actions/runs/53234645063/job/164855601728) and [Arm64](https://github.com/freecomputation/theseus/actions/runs/53234645063/job/164855601823) jobs compiled Rust and C for their own Linux architecture. [hosted.py](metal/hosted.py) substitutes ordinary user processes for guest launches. T denotes the Rust adapter and L denotes the C service in those logs. A cold row means process exit and restart. The image, physical processor and kernel were never replaced by that test.

Each architecture passed the same 815 cases and the separate 36,230-exchange [pseudo-terminal check](metal/test.py). The [cross-check](compare.py) independently validates all three failure logs and then sorts only the two writer outcomes within each race. Every other field agreed, including the actual wire responses. The identity of the winning process varied. See the [comparison](evidence/compare.txt), [x86-64 log](evidence/x86.jsonl.gz) and [Arm64 log](evidence/arm.jsonl.gz).

GitHub documents these [hosted runner types](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) as VMs. No physical target was available. The [bench procedure](metal/README.md) distinguishes a native run on a known physical host from an actual physical kernel or power-loss test. Neither physical result is claimed here.
