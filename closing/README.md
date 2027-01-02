# What survives replacement?

Free Computation · Theseus · Closing report and Experiment 49 · 1 January 2027

[Four-page paper](Theseus-Closing.pdf) · [Interactive article](https://freecomputation.org/closing.html) · [Proof](criterion.md) · [Methods and data](testing.md) · [Prior evidence](ledger.md) · [Physical bench](metal/)

**A replacement needs enough information to tell apart every history that can require a different response. It also needs a way to make the right effect happen exactly once and to finish.** A machine can satisfy the first condition and fail the second.

## Answers to the three closing questions

| Question | Finding | Boundary |
|---|---|---|
| When is replacement impossible? | Two indistinguishable pasts requiring incompatible decisions defeat any zero-error strategy. Even with enough information, recovery fails if no available procedure can enforce the required behavior and finish. | The [criterion](criterion.md) gives a finite test with explicit states, procedures, interference and progress conditions. It makes no decision claim for arbitrary programs. |
| How much of the old system must survive? | For this service, **43 logical bits** suffice for the committed application state, including a visible device bit and the last receipt. Any smaller standalone fixed record fails. | The proof counts one specific interface. Delivery, the client's pending input, static code and control of writes remain necessary assumptions. |
| Has this worked on physical hardware? | QEMU and native Linux processes on hosted x86-64 and Arm64 VMs passed. No physical target was connected. | **Physical validation remains open.** No claim of bare-metal handoff, power-loss recovery or arbitrary operating system replacement follows from these runs. |

## One bit that a full report misses

Consider two executions of [Experiment 48](../future/) with the same command bits, both zero. Add a device light that toggles on an odd input word. The light starts off. At recovery the client can ask immediately for the last application report and the light's current value.

| Input words | Stream after request 1 | Stream after request 2 | Cursor after request 2 | Light | Six-byte record |
|---|---:|---:|---:|---|---|
| 0, 0 | 0 | 1 | 2 | Off | `000400000004` |
| 1, 32 | 1 | 1 | 2 | On | `000400000005` |

On request two the differing bit rotates left five places and cancels against the difference in the input addends. Every field in the application report now agrees. The histories have different device effects. Both guest implementations reproduced the pair in the [recorded tests](evidence/faults.jsonl.gz). The light is a logical register in the commit record, with no external physical lamp.

For the original Full interface, an unknown cut among requests 1–100 takes 42 bits. For the expanded contract the exact count is 6,682,969,112,576 active statuses. Counting startup and halt as well gives 6,751,688,589,313. Both fit in 43 bits and exceed 42 bits of capacity. [The proof](criterion.md) gives both the lower bound and the construction. A known cut can reduce the width. For example, any known active cut from 7 onward takes 36 bits in this expanded contract.

## Which dependencies were removed?

A [six-byte head](record.py) with five padding bits replaces the application's previous directory, input history, individual reply log and separate device journal. A fresh process can reconstruct the current report without a request number. One client supplies immutable requests in sequence. A retry of the last ID receives the saved result, reconstructed from the head. No earlier receipt is promised. A sender need not stay alive after transfer.

One authoritative store must still serialize competing updates. Both the receipt and the device share its atomic replacement. The application record cannot prevent an uncooperative writer from overwriting it. With an independent, unreadable counter that accepts every increment and loses the acknowledgement, retry can duplicate an effect and skipping can omit it. The [finite checks](model.py) and [negative controls](controls.py) show exactly where those failures arise.

The host remains active during local recovery. A [separate transfer](blind.py) removes the running sender and its prefix history from the receiver's inputs. It still relies on an ordered artifact transfer and known program. These are complementary experiments. The [evidence ledger](ledger.md) explains why previous memory, TCP, journal and application results cannot simply be combined into a claim about the whole machine.

## Tests and attempts to falsify the result

* **624 killed publishers** across both directions. At every request, the paired tests kill the publisher before rename, after rename or after directory sync. Eighteen additional cases within that total also retire the source VM before booting the destination. A retry committed 208 missing operations and recovered 416 existing receipts.
* **101 races** between two processes proposing the same transition. One commit won each race. Stale attempts could not undo the winner when all writers used the gate.
* **90 additional cases** cover the two histories above and changes to each of the 43 bit positions on both guests. The [815-case archive](evidence/faults.jsonl.gz) records all three categories.
* **24 transfers** between independent jobs used a [144-byte application payload](evidence/heads.bin). The [replay](evidence/replay.txt) verified the statuses, input prefixes and new requests through halt. The receiver never needed the current run's prefix trace.
* **Two native architectures** reproduced the 815 cases as user processes. [All fields agreed](evidence/compare.txt) after accounting for which producer won each race. Both also reproduced the earlier serial transcript through pseudo-terminals.

The [original QEMU run](https://github.com/freecomputation/theseus/actions/runs/53234114118) and [independent repeat](https://github.com/freecomputation/theseus/actions/runs/53234645063) are public. Fresh prefixes and race winners vary. The [trial guide](testing.md) records the initial integration failure, the correction, exact schedules and coverage, raw formats and reproduction commands. The universal statement for this model comes from the proof. Tests check particular implementations and histories.

From the repository root, using Linux and Python 3.11 or later, replay the evidence with

```sh
python3 -B closing/model.py
python3 -B closing/controls.py
python3 -B closing/verify.py
python3 -B closing/compare.py
```

The [paper source](paper.py) builds the PDF with ReportLab 4.4.10 using `python3 closing/paper.py`.

## Closing decision

This closes the mathematical and software investigation for the stated bounded service. The finite proof depends on declared observations and admissible operations. Exact state equivalence and durable completion records have prior literature, linked in the proof. There is no priority claim. The outstanding empirical question is whether a specified physical system satisfies the same assumptions under measured faults. A [bench protocol](metal/) describes what would supply new evidence and what would still be untested.
