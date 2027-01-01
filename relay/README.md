# From the last bit to a different operating system

Free Computation · 1 January 2027 · Experiments 37–41

[42 · Replacing the witness](replacement.md) · [43 · Replacing the journal](journal.md)

[Recorded run](https://github.com/freecomputation/theseus/actions/runs/53213257755) · [Trial log](results.txt) · [Independent audit](audit.py) · [Proofs](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/probes.md) · [Website](https://freecomputation.org/relay.html)

Two independent implementations of a bounded workload exchanged ownership
after each completed request. One ran in the Theseus kernel, the other
as Linux PID 1. Across three workloads and both starting orders they
completed **600 transfers**. Each of the six runs preserved every report
and the final contents of the modeled disk. In separate trials Linux
recovered from loss of Theseus during every one of the 101 requests.

## What crosses the boundary

The workload combines an arithmetic task, a rolling 32-bit stream and
a cursor on eight sectors. The next request changes the stream and writes
one or two sectors. The arithmetic task sums 1,000 down to 1. Each request
runs 40 instructions until the last three instructions halt it. Different
histories can reach the same sum. We compare the full report including
generation, instruction count, program counter, halt state, four registers,
stream, cursor and encoded continuation.

* [Theseus](guest.rs) runs as a freestanding i686 kernel with its own
  memory allocator, paging and serial driver. The build uses a temporary
  copy of the [exchange kernel](../exchange/kernel.rs) and selects the
  relay loop immediately after paging setup. It uses the [Rust task interpreter](../equivalence/model.rs)
  and the [existing codec](../exchange/ready.rs).
* [Linux](init.c) boots a separate x86-64 kernel with a static C initramfs
  program. It computes sums in groups of ten, rebuilds arithmetic history
  on installation and implements the parity code independently. The guests
  share a wire specification and no task code.
* The [external witness](witness.py) knows the input and previous committed
  state. It checks every proposed result and controls all modeled writes.
  It stores the report, encoded frame and updated sectors in one SQLite
  transaction. A new owner receives only an installation opcode and the
  latest seven-byte frame, serialized as hex on COM1. A fresh computation
  uses a reset opcode. The final report has no successor.

**Seven bytes count the recovery payload only.** The host also retains
the client input sequence, journal, ownership epoch and modeled disk.
It sees full proposals and provides reliable coordination. The VMs
have separate RAM. The output device is implemented by the witness
instead of the earlier guest IDE driver. Each guest has one virtual CPU,
no network and no attached disk. These trials preserve application-level
continuity across two guests. They do not migrate arbitrary address
spaces, live TCP connections or an entire physical host.

## 37. Adaptive inspection

A clean report needs at least 48 of the 49 positions. Skipping two
would hide a required refusal. Once a fault has been observed along
the path for a legal report, one more uninspected change could turn
correction into refusal. At most one single-error location can therefore
save a probe for each clean report. The worst case requires 49.

The earliest possible refusal for this code is **17**. The kernel reads
32–47 and 49 first. Their parity must be even. An even result with an
illegal rank cannot be repaired in one flip. For generation 66, cursor 1
and stream zero, flipping 47 and 49 produced this certificate. The
[lower bound](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/probes.md)
covers all sets of fewer than 17 coordinates, including those chosen
adaptively.

The model stages bits in separate volatile byte slots. Each inspection
is one logical probe. Staging, transport and CPU instructions are excluded.
The kernel tried every mask through weight two on the first report,
reserving position 3 for last. The 17-probe example was tested separately.

| Changes | 48 probes | 49 probes | Outcome |
| ---: | ---: | ---: | --- |
| 0 | 1 | 0 | Exact report |
| 1 | 1 | 48 | Exact report |
| 2 | 255 | 921 | Refusal |

## 38. Changing probabilities

When the cost distribution covers clean words and single flips, leave
a most likely faulty position until last. A fault there is the one
single change that can be resolved without inspecting it. Double errors
still require refusal. Their cost has zero weight in this particular
objective.

We ran 100 reports in each of three announced regimes. Each has 60
intact cases, 30 flips at a designated position and 10 flips at position
2. The test replays each regime with four policies. The three fixed
policies leave 3, 17 or 31 last. The fourth changes with the regime.

| Designated position | Last 3 | Last 17 | Last 31 | Change with regime |
| --- | ---: | ---: | ---: | ---: |
| 3 | 4,810 | 4,840 | 4,840 | 4,810 |
| 17 | 4,840 | 4,810 | 4,840 | 4,810 |
| 31 | 4,840 | 4,840 | 4,810 | 4,810 |
| Total probes | 14,490 | 14,490 | 14,490 | 14,430 |

The [separate enumeration](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/probes.txt)
also checks all 49 fixed choices. The regime is supplied to the policy.
These are deterministic frequency tests. No online learning, latency
reduction or change to the 49-bit frame is claimed.

## 39. Untrusted proposals

A valid frame alone cannot prove the sender told the truth. If two
histories have different required replies, a sender can substitute the
other history's exact legal word. A receiver with no independent evidence
sees exactly what it would see in the honest execution of that history.
It cannot both accept the honest message and reject the substitution.

We therefore moved authority to the external witness. It recomputes
the required output from the committed predecessor and trusted request.
It compares the entire canonical proposal, requires the current ownership
epoch and next request number, and alone can commit. This spends additional
trusted computation and storage. It assumes a correct witness and isolated
communication paths. It cannot compel a sender to respond.

At requests 1, 2, 49, 100 and 101 in each direction the active guest
deliberately changed its stream by one and encoded the changed state.
The test checked that it was internally consistent. In all ten trials
the witness rejected the wrong result, a truncated proposal, a substituted
report and an out-of-order request. The other OS resumed from the last
commit. The terminal report has no encoded next state. These trials
exercise application faults, with no claim of containment of arbitrary
hostile software.

## 40. Failure during a request

The invariant is that the journal contains exactly one row for each
committed request in order, and its output sectors reflect this prefix.
Initially it is empty. A rejected proposal changes nothing. A valid
proposal extends the prefix by exactly one in the same transaction as
its writes. Ownership changes advance a separate epoch. An earlier
epoch cannot extend the journal. Reopening it selects the same last
committed prefix. This argument assumes one serialized witness and
atomic durable transactions on the surviving host.

| Failure injected into Theseus | Cases | Recovery |
| --- | ---: | --- |
| Kernel triple fault after a partial serial reply | 101 | Retry each request position from the preceding commit |
| VM terminated after the proposal, before commit | 7 | Fence the old proposal and retry |
| VM terminated just after commit | 7 | Reject the duplicate and continue after the commit |

The kernel fault occurs after private task state has advanced. The test
emits a partial line and triggers an unhandled exception with an empty
interrupt table. QEMU exits with reboot disabled. No final guest export
runs. The other two controls terminate the disposable VM process from
the host at cuts 1, 2, 49, 50, 99, 100 and 101.

The runner closes and reopens SQLite after each loss and gives Linux a
new epoch. For a lost first request Linux starts at zero. After the last
commit the computation is already complete. A retried request may execute
twice. Only the effect in this transactional output model commits once.
The witness process and input source survive. Power failure, host loss,
arbitrary external effects and asynchronous real hardware faults remain
outside the experiment.

## 41. Alternating operating systems

Both systems first ran uninterrupted. The reference workload matched
[the original CSV](../exchange/results.csv) on all 101 reports. The two
additional workloads exercise boundary input values with two-sector
writes and mixed arithmetic inputs with varying command widths.

For each workload both orders ran for 101 requests. At each of the
100 nonterminal cuts, the outgoing guest released its active task
and the witness advanced the epoch. The receiver decoded the committed
frame and returned a full report before another input was issued.
The runner checked equality with the committed report. Both OS instances
remain booted in this trial. A release resets the logical task, without
a claim that every copy has been physically erased.

| Workload | Theseus first | Linux first | Agreement |
| --- | ---: | ---: | --- |
| Original | 100 transfers | 100 transfers | All reports and final disk |
| Boundary inputs | 100 | 100 | All reports and final disk |
| Mixed commands | 100 | 100 | All reports and final disk |

Both implementations independently corrected all 49 single flips
and refused all 1,176 pairs on the first reference frame. These wire
checks are separate from the six alternating trials.

## Reproduction

For a quick independent check, from the repository root run
`python3 relay/audit.py` with Python 3.10 or newer. It recomputes the
expected report and disk digests directly from the workload, verifies
the recorded digests and checks the trial matrix. It cannot attest
that a VM ran. The [live runner](test.py) performs the guest comparisons.

For the full replay use Ubuntu 24.04, rustup, GCC with static libc, cpio,
Python 3 and QEMU x86. The [workflow](../.github/workflows/relay.yml)
provides the setup. The build downloads the distribution's virtual
kernel package and unpacks it in a temporary directory. It never installs
or boots that kernel on the host.

```sh
set -eu
rustup target add i686-unknown-linux-gnu
work=$(mktemp -d)
sh relay/build.sh "$work/guests"
python3 -u relay/test.py "$work/guests" > "$work/run.txt"
python3 relay/audit.py "$work/run.txt"
```

The [record](results.txt) contains 131 trials with 13,231 committed
reports. T means Theseus and L means Linux. The orders TL and LT give
the first and second owners. The changes field counts planned alternating
transfers only. Each row ends with SHA-256 digests of the ordered report
lines and the final 1 MiB modeled disk. Boot banners identify the guest
versions. The original run used Linux 6.8.0-163-generic. Future package
versions can differ. CI compares the behavioral records independently
of the boot banners.
