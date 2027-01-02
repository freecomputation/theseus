# When is exact replacement impossible?

[Closing experiments](README.md) · [Finite checker](model.py) · [Experiment 48](../future/proof.md) · [Journal handoff](../relay/journal.md)

A successor can know the right answer and still be unable to prevent a second write. We ask two separate questions. **Does enough information survive to determine the required behavior? Can the available operations enforce it and finish?**

## 1. Information at a clean cut

Fix a deterministic specification, allowed cuts and common legal continuations. Make refusals explicit and count the required observations, including status, the ordered replies, halt and the visible state of committed devices. Include a pending request and any outstanding obligation when relevant. Timing matters only if the contract observes it.

For each history $h$, let $F_h$ map every finite continuation to its required observations. Include the empty continuation if status is due immediately. Let $E(h)$ be the **total** surviving state on which the continuation can depend, including any surviving controller, client evidence or device. Assume no other history-dependent input.

$$
E(h)=E(k) \quad\Longrightarrow\quad F_h=F_k.
$$

**Necessity.** If this fails, choose a common continuation on which the prescribed observations differ. With identical evidence and identical inputs the surviving system cannot guarantee both outcomes. Extra scratch space or a random guess cannot give zero error.

**Information sufficiency.** If this holds, each evidence value identifies one future behavior. For a finite service with access to the evidence, a table can select a representative. Two representatives of the same class give the same next observation and have equivalent successors, by considering all words beginning with the same command. Induction gives every future reply and permits another replacement whenever the invariant is re-established. This construction assumes executable transitions and control over the required effects. It gives no right to alter an inaccessible device.

For $K$ distinct behaviors with a standalone, freely chosen fixed-width representation, the minimum is $\lceil\log_2 K\rceil$ bits. Multiple encodings can attain it. Bits of a surviving device or a trusted sequence number may carry some of the distinctions. A shorter message can then suffice. If participants have different side information, use the [appropriate handoff model](../continuity/theory.md). A surviving device may distinguish histories internally even if the worker cannot read its state.

## 2. Exact count for Full with a committed device bit

Use the [Theseus transition](../equivalence/model.rs). The generation $g$ starts at zero, as do cursor $c$, stream $s$ and device bit $d$. On a fresh request $(x,b)$ the cursor advances by $1+b$ modulo 8. The next stream is the old stream rotated left by five, XOR the sum $x+g$ modulo $2^{32}$. The device toggles if $x$ is odd. Recovery must report the current Full state and $d$ before receiving a request or retry. The arithmetic fields follow from $g$.

Consider **active cuts** $1\le g\le100$. For a given $g$ there are $m_g=\min(g+1,8)$ reachable cursors and each admits all $2^{32}$ streams. Choose the command bits to obtain the cursor and vary the last word to obtain the stream.

* At $g=1$, $s=x_1$ and $d$ equals its low bit. No extra distinction is needed.
* At $g\ge2$, flip the low bit of $x_1$ and replace $x_2$ by $((x_2+1)\mathbin{\oplus}32)-1$ with 32-bit wraparound. The first stream difference rotates to 32 and cancels on request two. The changed second word has its original parity. Thus $d$ changes while $g,c,s$ stay fixed at every cut from two onward. This extends the [cancellation example in Experiment 43](../relay/journal.md).

Status distinguishes any two different tuples. Conversely the tuple determines the report and all future transitions. Since $\sum_{g=1}^{100}m_g=779$, the number of classes is

$$
K=(2\cdot779-2)2^{32}=6{,}682{,}969{,}112{,}576.
$$

The standalone minimum is **43 logical bits**. One encoding appends $d$ to the [42-bit Full rank](../future/proof.md) and leaves unreachable pairs unused. For a known cut at or beyond request seven, 36 bits suffice and are necessary. The 43-bit count concerns committed active state. It excludes initial and terminal records, transport framing, failure detection and any mechanism required to obtain a consistent record. The additional bit here represents an observable device. A physical write to an unrelated device is a separate problem.

## 3. Control of effects and progress

Here is an exact criterion for a **finite** recovery model at command boundaries. Assume the controller can track its current set of possibilities until the next loss. At each reset it must handle every configuration the contract allows for the surviving evidence. A configuration includes the reference state and the actual state of all relevant actors, devices, outstanding requests and delayed messages. Record any violation in a permanent failure state. At a decision point, let $B$ be the set of configurations consistent with everything the recovering controller has observed and retained. Include its retained memory in the model. A controller must use one strategy for the entire set.

List available procedures for handling one command, including recovery when needed. A procedure may branch on fresh observations, such as an atomic device response. Include all legal interference and failure schedules. Require safety throughout and completion under the stated progress assumptions, such as eventual access and a sufficiently long failure-free interval. After each possible observation, group the resulting configurations that the controller still cannot distinguish. At a memory loss, include all histories compatible with the remaining evidence. Treat further replacement as an allowed command if required.

1. Start with all nonempty sets of compatible configurations with no violation.
2. Delete any set for which some legal command has **no** available procedure that meets the safety and completion requirements and leaves every possible successor set in the current collection.
3. Repeat until no deletion is possible. Safe terminal states with no further obligations may remain.

**Proof.** Every deletion certifies impossibility by induction on the deletion round. Some command forces a violation, a failure to finish under the specified assumptions, or a previously losing successor. Conversely, at stabilization choose a witnessing procedure for each remaining set and command. By induction each completed command is correct and preserves the condition for the next one. Every safety prefix is covered. Progress follows from the separate completion requirement on each procedure. Finite sets ensure stabilization. This characterization assumes an exact model of the observations and possible successors, and enough retained controller memory to implement the selected strategy. If the model omits a procedure or fault, the conclusion is relative to that restriction. When these procedure outcomes and progress guarantees are supplied as finite tables, deletion is a finite test. It does not decide termination of arbitrary programs.

In particular, the required authority is the ability to enforce one legal committed history. Several workers may safely attempt the same transition when a shared device accepts its effect only once. A live predecessor able to write outside that rule can invalidate even a perfect state transfer.

## 4. Conflicting decisions after a crash

Suppose one known request must increment an external counter exactly once. The sender can fail just before or just after the increment, before an acknowledgement. The replacement sees the same pending request in either case. The counter is unreadable, each retry increments unconditionally, and no other evidence can arrive. The client requires completion.

| World | Already applied | Retry once | Skip |
|---|---:|---:|---:|
| Before increment | 0 | 1, correct | 0, missing |
| After increment | 1 | 2, duplicate | 1, correct |

The two histories need opposite decisions. Any fixed number of additional increments produces totals differing by one. Waiting forever violates completion. This impossibility concerns that interface. If a separate receipt is written first, a crash can leave a receipt for a missing effect. If it is written last, a crash can leave an effect without a receipt.

A trustworthy atomic receipt suffices if old writers have been fenced out. Read it, retry only if absent, and atomically commit the effect with its receipt. A crash before this commit leaves both absent and a crash after it leaves both present. Repeated recovery preserves the invariant. A stale writer can defeat an unprotected read followed by a write. For example, after a receipt says “not applied,” an old delayed attempt may increment just before the new attempt. The total becomes two.

An alternative is a device that atomically applies at most one effect for the same immutable request identifier and retains the result. Retry at that device even if a previous attempt could still arrive. After the first successful application, all retries have no effect. With eventual service, the request completes. Reuse of identifiers, prematurely forgotten receipts, conflicting payloads and independent devices outside the commit rule are excluded. The Theseus comparison against the expected predecessor uses the same principle for a single ordered stream. Generation numbers never repeat in one run. A proposal derived from an old generation cannot commit after another proposal advances that generation, provided all writers use the same authoritative store and respect its serialization rule. For prior work on durable completion records and locating them after migration, see [Lee et al., *Implementing Linearizability at Large Scale and Low Latency*, §§3–4](https://web.stanford.edu/~ouster/cgi-bin/papers/rifl.pdf).

## 5. What was enumerated

From the repository root run `python3 -B closing/model.py`. It uses only the standard library. These are finite checks of the examples, separate from the VM trials.

* **Information.** A two-bit stream, four cursor positions and halt on request five give eight possible requests. Each reply exposes cursor, stream, device bit and halt. A later request receives a fixed refusal. In this smaller example the generation is inferred from halt. The checker enumerates all 4,680 prefixes at cuts 1–4 and all 4,096 four-command continuations from each reachable state. Four commands reach halt from every cut. All shorter words are prefixes and later observations are fixed. Exact trace comparison over **393,216 trajectories** finds 8, 24, 32 and 32 classes by cut, 96 in total.
* **Alternatives.** Check all 32 subsets of $g,c,s,d,p$ where $p=s\oplus d$ with $d$ in the low position. Four subsets suffice. The three inclusion-minimal choices retain $g,c$ and any two of $s,d,p$. The fourth retains all five. This is a statement about those fields. It gives no special status to any particular representation.
* **Effects.** Toggle three facilities independently. A readable receipt gives a single truthful snapshot before delayed traffic. A fence blocks all later attempts by the old writer. Atomic duplicate suppression accepts only the first increment for that request. Try every deterministic retry or skip policy on the available snapshot, both possible initial effect counts and four schedules for one old attempt (absent, before the action, before the acknowledgement or after it). The count must be one at acknowledgement and at the end. The **192 cases** cover 24 policies across the eight configurations. Seven policies work in their respective configurations. At least one works exactly when duplicate suppression is present or both a readable receipt and a fence are present. Both orders of separate writes fail across an additional 24 cases. The model checks one pending request with a fixed acknowledgement.
* **Scope.** The script evaluates the large count from the formula. Only the reduced instances are exhausted. The proofs supply the general reasoning. The script does not enumerate all recovery procedures for real operating systems.
