# Theseus evidence ledger

[Closing report](README.md) · [Repository](../README.md) · [Prior record through Experiment 48](https://github.com/freecomputation/theseus/tree/ca2742db603ce93c0a2b95f9235a4de03972488c)

This ledger separates the earlier results by the promises made to a client. A result for one row cannot silently supply a missing guarantee in another. The handoff size, fault schedule and surviving resources belong to the same experiment.

## What must survive?

**Exact future replies.** Fix the service, legal commands, observer, replacement points and failure model. At a replacement point, consider two possible pasts that leave the successor exactly the same usable evidence. If some common continuation requires different replies, an exact successor is impossible. It would have to make two different decisions from the same evidence. To refute a proposed recovery rule, supply the two pasts and that continuation.

For a fixed deterministic interface with a known initial program, reliable delivery and no other information, the solution is to send the class of histories with identical future replies. Equal classes stay equivalent under the same commands. This gives both a lower bound and a construction. If there are $K$ classes, the minimum fixed width is $\lceil\log_2 K\rceil$ bits. This is classical state equivalence. The [proof and six concrete counts](../future/proof.md) specify the actual Theseus machine.

**External effects.** Suppose a device accepts an irreversible command, loses the acknowledgement and offers no way to query the result or suppress duplicates. Compare that with losing the command before it reaches the device. If all surviving evidence is identical, retrying duplicates the first effect and skipping omits the second. Waiting forever violates eventual completion. This argument needs the stated device assumptions. The [transactional witness](../relay/replacement.md) avoids this ambiguity for its own modeled sectors by committing the report and effects together.

**Later replacements.** A successor can have enough evidence to answer its own questions and still lack what the next owner needs. With differing receivers and fresh context, check the [conditions for repeatable handoffs](../continuity/theory.md). Every set of possibilities remaining after installation and subsequent commands must fit a legal outgoing label when another handoff is required.

## What the previous experiments actually preserved

| Evidence | Checked outcome | What remained available |
|---|---|---|
| [Guest processor and memory reuse](../reclaim/) | Theseus reused a virtual CPU and reclaimed 255 MiB of guest RAM while a client remained connected. | The VM stayed up. Theseus was already present on the other virtual CPU. |
| [Bounded TCP endpoint, Experiment 23](../exchange/record.md) | Two live runs each kept one connection through 100 switches. The conditional minimum of 176 bits covers three TCP fields. | Application context, a controlled peer and additional control state. Each live control record occupied 338 bytes. |
| [Model and kernel exchange, 24–27](../exchange/record.md) | The model preserves reports and logical disk states. Four switching runs matched uninterrupted executions. In two altered cases the correct final sum coexisted with 100 wrong reports each. | The same VM, device state and agreed protocol. The [Lean proof](../equivalence/Simulation.lean) concerns the transition model. |
| [Guest loss and alternation, 40–41](../relay/README.md) | Linux recovered after 115 induced losses of the Theseus guest. Six planned runs made 600 transfers. | A trusted input source, transaction witness, epoch and journal. A retried request could execute twice with only one modeled commit. |
| [Worker replacement, 42](../relay/replacement.md) | After 604 forced process deaths across the suite, all 1,414 committed reports matched. Each of 24 two-candidate contests had one winner. | A trusted controller, both booted guests, serialized SQLite transactions and the surviving database. |
| [Journal replacement, 43](../relay/journal.md) | 1,400 local moves included 800 interrupted moves. A separate set of 74 runs continued on a different OS boot after the source guests and controller exited. | The local mover retained paths and epoch. The cross-runner protocol relied on ordered jobs and a bundle of reports, sectors and metadata. Physical host identity was unknown. |
| [Delegation, 44–46](../continuity/horizon.md) | For three signed indices, one, two and three planned transfers require peak capacities of two, four and six labels. | An external source supplies the reader's index. The finite-horizon result also supplies the stage and plan. |
| [Future replies, 48](../future/testing.md) | 3,600 alternating handoffs and 12 transfers between fresh boots matched controls. Both Full and Match need 42 logical bits when progress is unknown. | Each sender exported before teardown. The host forwarded a rank in a padded 64-bit field, retained the test record and supplied future requests. The profile stayed fixed. |

The [blind relay, Experiment 47](../quantum/) scored a single guess with errors permitted. Its software results provide no evidence for exact recovery or a physical quantum handoff.

## What independence would mean

Use the following checks when removing a dependency.

- **State.** Count every readable copy, including old inputs, timing, disk contents and receiver context. A known cut can reduce the Full width from 42 to 35 bits at cuts 7 through 100. The information has moved to the party supplying the cut.
- **History.** Name the retrospective questions the successor must answer. At a known cut $k$, replay of all arbitrary input pairs costs exactly $33k$ bits in the [journal model](../relay/journal.md). At cut 100 that is 3,300 bits. Preserving future Full replies at the same cut costs 35. These are separate obligations.
- **Authority.** Identify what prevents two holders of a copied message from committing. Logical retirement, destination checks and physical erasure are separate properties. A correct reply alone gives no exclusion guarantee.
- **Progress.** State who delivers subsequent requests, where a completed effect can be observed, and which resources eventually recover. Safety through a pause gives no bound on its duration.
- **Hardware.** The earlier [standalone boot image](../bare/) was tested on emulated CPU models. A new runner boot ID, a native process or a QEMU machine does not establish bare-metal replacement. A physical claim needs a recorded hardware run of the specified protocol.

## Where this series ends

A bounded continuity result is complete when it names the obligations, identifies the surviving resources, proves why the necessary distinctions cannot be lost, gives a working reconstruction and specifies what observations would falsify it. A new device, observer or fault assumption changes the problem. The earlier experiments do not jointly establish one system with every guarantee in this ledger.

To check the recorded data and finite models, run the following at the repository root with Python 3.11 or later and assertions enabled. These commands replay records and run host checks. Live boots and fault injections require the linked experiment procedures.

```sh
set -eu
python3 relay/audit.py
python3 relay/audit42.py
python3 relay/audit43.py
sh continuity/check.sh
python3 continuity/test46.py
python3 continuity/audit46.py
python3 future/check.py
```
