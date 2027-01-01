# How much must survive a handoff that can happen again?

Free Computation · Experiments 44 and 45 · 1 January 2027

[Implementation and records](README.md) · [Shift-register proof](relay-bound.md) · [Earlier paper](https://freecomputation.org/papers/continuity.pdf)

## Contract

[Experiment 43](../relay/journal.md) counted the information needed for
future replies separately from the information needed to reconstruct a
history. Now the outgoing owner must prepare a message **before** learning
which service will take over. That service may itself have to pass on the
work. The question is whether a sufficient message
for the first service remains sufficient for a succession of services.

Use a finite deterministic Mealy machine with reachable states $Q$,
finite commands $A$, transitions $T$ and vector replies $O$. Include
any required finite monitor in the state. Every command is legal at
every state, with refusal encoded as a reply if needed. A receiver $r$
has a fixed projection of the reply vector and a context function
$z_r:Q\\to Z_r$. The environment supplies $z_r(q)$ once when $r$ takes
over in true state $q$. The receiver must give the projected reply to
each subsequent command. It observes the commands and its own replies.
The environment maintains the truth for context readings. Its cost is
outside the message bound.

Initially the sender knows the state. At each cut it chooses one of a
fixed set of labels. The next owner is then selected freely. It learns
only its own identity, its fresh context, the label and the static
protocol. It has no prior transcript, step number, previous owner ID,
timing signal or separate store. It does not learn the true state on
a later send. There is no limit on local processing or memory between
cuts. Zero-error correctness is required for all finite histories,
commands and allowed cuts, including consecutive cuts with no commands.

We minimize the number of distinct labels. For $K$ labels the minimum
fixed width is $\\lceil\\log_2 K\\rceil$ bits. This excludes transport,
error protection, progress guarantees and physical enforcement of
exclusive effects. In particular a predicted grant is an output, not
an uncopyable right. This work does not remove the trusted coordination
assumptions of Experiments 42 and 43.

## Experiment 44 · One handoff

Call two states equivalent for receiver $r$ if every finite command word
gives the same projected reply sequence. Start with one class. Refine by
the tuple, over all commands, of the immediate projected reply and
previous successor class. By induction, round $d$ captures agreement
through length $d$. Refinement stabilizes on a finite set. Equality at
the fixed point is equivalence for all finite words.

Put an edge between two states when some receiver has equal context in
both and can distinguish them. Equivalence is tested on the entire
future without checking for more context readings. Different receivers
can contribute different edges.

**Theorem 1.** The minimum one-time label count is the chromatic number
of this graph.

**Proof.** A shared label across an edge would present identical inputs
to a receiver that must answer differently. Conversely, in a proper
coloring the receiver can select any state of the given color consistent
with its context. All such states have the same projected behavior for
that receiver. Running a representative suffices. ∎

For one context-free observer this recovers ordinary machine
minimization. With several projected observations and no contexts,
equivalence for their joint observation is the intersection of their
individual equivalences. Count reachable tuples of classes. Summing
the separate widths can overcount shared information. With receiver
contexts, compatibility need not be transitive at all.

**Five-position example.** In [ring.json](ring.json), command 0 advances
a pointer modulo five and command 1 reads it. Receiver i has a single
ambiguous context for adjacent positions i and i+1 modulo five. A sender
told which receiver will take over needs one bit to split that pair.
Without that knowledge the graph is the odd cycle of length five.
Alternating two colors around it fails on the last edge. Labels
0,1,0,1,2 work. The [compiler](compile44.py) refutes every one of
the 32 binary assignments. For [one bad map](examples/bad.json) it gives
two access histories, a shared code and context, and a
[read returning 0 versus 4](examples/refutation.json).

## Experiment 45 · Arbitrarily many handoffs

A block is a nonempty set of possible states denoted by one label.
For a block $B$, receiver $r$, and context value $z$, write
$D=B\\cap z_r^{-1}(z)$. For a command word $w$, let $T_w(D)$ be
the pointwise image, including the identity for the empty word.

**Theorem 2.** The minimum reusable alphabet size equals the least
number of blocks in a family with the following three properties.

1. Their union covers $Q$. Overlap is allowed.
2. No block contains an edge from Theorem 1.
3. For every nonempty $D$ and every word $w$, some block contains
   **all** of $T_w(D)$.

**Necessity.** For each used label collect every true state at every
boundary where the protocol can emit that label. Every reachable state
can be the first boundary. The next receiver could be the last, so
Theorem 1 excludes every edge from each block. At a fixed label,
receiver and context, all states in $D$ present identical evidence.
A common command word produces identical local processing and therefore
the same outgoing label. The block for that label contains the entire
image. This argument allows arbitrary internal memory and encoders
depending on the receiver's entire local history.

**Sufficiency.** Initially send any block containing the state. On
installation take the intersection with the given context. Track
the image of this set under the actual commands. Property 2 guarantees
a unanimous projected reply at each step, since all starting candidates
agree for every word. At the next cut choose a block containing the full
image, which exists by property 3. It still contains the true state.
Induction covers every finite chain. ∎

**Computability.** There are finitely many subsets. For each intersection
close its images under all commands until no new subset appears.
Singleton images need only the covering condition. To prune candidates,
start with the conflict edges and take every pair that can reach one
under a common word. Keep such a pair forbidden only if it can enter at
least one receiver with equal context. That receiver could execute the
entire word without another reading and then hand off into a conflict.
This is a necessary condition, not a sufficiency test. The context check
belongs at entry, never at intermediate steps of this reachability test.

The [solver](chain.py) first attempts a minimum coloring of these
propagated conflicts. If it fails closure, enumerate independent
subsets as candidates and search upwards from that coloring's size.
Each unmet requirement is a set that must fit inside at least one
selected block. Branch over every such candidate. A largest selected
block of size k forces every distinct size-k image of its context
intersections to be a whole selected block, which gives a further safe
pruning rule. Singleton blocks always suffice. The search can be
exponential in the number of candidate sets, which can itself be
exponential in the state count.

## Why overlaps can matter

For $n\\ge3$, use states 0 through $n-1$. Each nonadjacent pair has a
receiver whose context confuses only that pair and whose reply is the
old state. Add a blind receiver with constant context and constant reply.
For each $j$ from 0 to $n-2$ provide a command sending even states to
$j$ and odd states to $j+1$. All states are reachable from 0.

Only adjacent pairs can share labels. A single transfer needs
$\\lceil n/2\\rceil$ labels by pairing neighbors. An adjacent pair stays
adjacent under every command. But if a blind receiver ever receives such
a pair, the next command can produce **any** adjacent pair. Each must
fit inside a label. No block has room for a third state. All $n-1$
adjacent pairs are therefore required, and they suffice. Avoiding all
pairs costs n singleton labels. A partition allowing no overlaps must
use those n singletons, since the required pairs overlap.

For [four states](path4.json) this separates two one-time labels from
three reusable labels. For [five](path5.json) the overlapping family
uses two bits while every closed partition needs three.

## A one-bit handoff with unbounded cost under repetition

This second family separates pair reasoning from the exact answer even
when propagating every pair through every common word.

Let $d\\ge2$. Use $2d$ states $(i,b)$, an index and a bit. The commands
rotate the d indices, swap indices 0 and 1, or toggle the bit only at
index 0. Replies precede transitions. The reader is supplied the index
and observes the bit. A blind relay receives constant context and
observes zero. All states are reachable.

**Theorem 3.** A single handoff needs one bit. The propagated conflict
graph also needs just two colors. Indefinite replacement requires exactly
$2d$ labels, or $\\lceil\\log_2(2d)\\rceil$ bits.

**Proof.** Sending the bit works once. Opposite signs of a common index
cannot be merged. Every command permutes indices, so two different
indices can never become equal under a common word. The conflicts are
just d disjoint edges, even after propagation.

Take a largest block of size k. It uses at most one sign of each index.
Rotation and swap generate all permutations, since conjugating the swap
gives adjacent transpositions. Conjugating the toggle permits flipping
each individual index. The blind receiver can therefore transform the
block into every signed selection of k distinct indices. Each image
has size k. By closure and maximal size, each must be an entire label.
The number of labels is at least

$$
\\binom{d}{k}2^k=2d\\binom{d-1}{k-1}\\frac{2^{k-1}}{k}\\ge 2d,
$$

since $2^{k-1}\\ge k$ for positive k. Singletons attain the bound. ∎

For [three indices](signed.json), a single handoff needs two labels.
The exact repeated solution needs six. Every pair of states belonging
to different indices remains pairwise compatible. The obstruction is
how many distinct sets of possibilities must be representable together.

The [shift-register family](relay-bound.md) gives a separate exact law
for a bounded number of intervening shifts. Its growth can be seen
directly from pairwise distinguishing words.

## Relation to established work

This is a finite synthesis result for the contract defined here. The
foundations include Moore's [distinguishability of sequential machines](https://doi.org/10.1515/9781400882618-006),
Witsenhausen's [zero-error side information and coloring](https://doi.org/10.1109/TIT.1976.1055607)
and the [characteristic-graph literature on computing](https://doi.org/10.3390/e26040338).
Theorem 2 uses the classical closed-cover idea from incomplete machine
minimization. See [Paull and Unger](https://doi.org/10.1109/TEC.1959.5222697)
and [Puri and Gu](https://web.cecs.pdx.edu/~mperkows/CLASS_573/Asynchr_Febr_2007/00229748.pdf).
Here a label creates a receiver-specific set after a private reading,
and closure applies to whole command words before the next reading.
The examples, arguments, compiler and measurements are provided for
review. We do not assert historical priority for these constructions.
