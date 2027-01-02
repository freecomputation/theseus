# How many replacements force the full cost of continuity?

Free Computation · Experiment 46 · 1 January 2027

[Interactive demonstration](https://freecomputation.org/horizon.html) · [QEMU report](horizon-tests.md) · [Trial record](results46.txt) · [Schedule generator](horizon.py)

[Experiment 45](theory.md) gave a family of machines for which a single
handoff costs one bit while indefinitely repeatable handoffs require
as many labels as there are states. We now give every receiver the
handoff number for free and tell everyone exactly how many handoffs
to expect. **Three handoffs still force the full state count.** Two
can be substantially cheaper.

## The machine and the cost

Fix an integer $d\ge 2$. The [signed-index machine](models.py) has
$2d$ states $(i,b)$, where $0\le i<d$ and $b\in\{0,1\}$. It starts at
$(0,0)$. Its commands rotate the indices by one modulo $d$, exchange
indices 0 and 1, or toggle the bit at index 0 alone. Replies precede
the transition. There are two possible services.

* A reader receives the current index at installation. On every
  command it must report the current bit.
* A blind relay receives no information about the state at installation
  beyond the message. On every command it must report zero.

All states are reachable before the first handoff. The initial sender
knows the current state. At each handoff the outgoing owner sends a
label **before** learning which service takes over. The new owner
knows its service, the label, its prescribed installation information,
the static protocol, the handoff number and the total horizon. No
previous transcript, outgoing owner identity, private memory from an
earlier tenure, timing information or other channel is available.
An owner can perform arbitrary local computation and retain information
while serving. It must use only what it has actually learned when it
later sends a label.

Any finite word, including the empty word, may occur between handoffs.
After the last handoff the service must continue to answer arbitrary
command words. Every choice of services and commands requires exact
answers. A protocol may use **different meanings for the same label at
different handoff numbers**. Let $K_h(d)$ be the minimum, over all
deterministic protocols with $h\ge 1$ handoffs, of the largest label
count at any handoff. The smallest common fixed width per handoff is

$$
B_h(d)=\lceil\log_2 K_h(d)\rceil.
$$

This counts message capacity. It excludes the supplied index and stage
information, transport framing, program text and working memory.
It does not minimize the sum of variable message lengths.

## The exact answer

Let $A(t,d)$ denote the minimum number of rows of a binary covering
array of strength $t$ on $d$ columns. See the [NIST introduction to covering arrays](https://math.nist.gov/coveringarrays/coveringarray.html) for the underlying combinatorial object. On every choice of $t$ columns
the rows must display all $2^t$ binary patterns.

**Theorem.** For every $d\ge 2$,

$$
\begin{aligned}
K_1(d)&=2,\\
K_2(d)&=\min_{1\le t\le d}
  \max\!\left\{\left\lceil\frac{2d}{t}\right\rceil,A(t,d)\right\},\\
K_h(d)&=2d \qquad (h\ge 3).
\end{aligned}
$$

In particular the third handoff can force the maximum even when
every service is allowed to change its encoding at every stage.

### What a label must represent

For each stage and each used label, collect the true states in all
executions that send that label at that stage. Call this set a block.
No block can contain both $(i,0)$ and $(i,1)$. A reader would receive
the same label and index but owe opposite replies to its next command.
Thus a block is a **signed subset** of the indices, with at most one
bit per represented index.

**Image lemma.** If a stage other than the last has a block of size
$t$, every signed subset of size $t$ must be contained in a single
block at the next stage. The containing block may depend on the subset.

**Proof.** Select the blind relay at the given block. Regardless of
which of its states is true, the relay has the same local evidence.
For any common command word its replies are all zero and its outgoing
label is the same. The entire image of the block under the word must
therefore fit in one next-stage block.

Rotation and exchange generate all index permutations. Indeed, rotate
to bring adjacent indices to positions 0 and 1, exchange them, and
rotate back. The same conjugation of the toggle permits an independent
bit flip at any chosen index. Consequently the image can be any
desired signed subset of size $t$. This proves the lemma. ∎

### One handoff

Send the bit. The reader combines it with the index and can track
the whole state. The blind service always answers zero. At least two
labels are needed for opposite bits at the same index. ∎

### Two handoffs

**Lower bound.** Let $t$ be the largest first-stage block size. Since
all $2d$ states must be covered, the first stage needs at least
$\lceil 2d/t\rceil$ labels. The image lemma requires the second-stage
blocks to cover every signed $t$-subset. Extend each such block to a
full row of $d$ bits by filling unrepresented indices arbitrarily.
The rows form a covering array, so the second stage needs at least
$A(t,d)$ labels. Minimizing the larger bound over $t$ proves necessity.

**Construction.** List the states in index order with bit zero, then
again in index order with bit one. Split this list into consecutive
groups of size $t$, allowing a shorter last group. Each group is a
signed subset because occurrences of the same index are $d$ positions
apart. Send the group number.

A first reader learns the exact state. A first blind relay tracks the
image of its group under the commands it receives. In both cases the
current possibilities form a signed subset of size at most $t$. Choose
a row of a fixed minimum covering array that agrees with every one of
these possibilities. Such a row exists by extending any smaller subset
to size $t$ first. Send its row number. The second reader looks up its
index and obtains the correct bit. A second blind service needs only
to return zero. Both stages attain the claimed joint budget. ∎

### Three or more handoffs

Suppose a common budget $K<2d$ works. At the first stage at least
one label covers two or more states. By the image lemma every signed
pair of distinct indices must fit in a second-stage block, since any
pair extends to the size of that first block.

Let $s$ be the largest second-stage block size. There are
$4\binom d2$ signed pairs and each block covers at most $\binom s2$.
Therefore

$$
K\binom s2\ \ge\ 4\binom d2
\quad\Longrightarrow\quad
\binom s2 > d-1
\quad\Longrightarrow\quad
\binom s2\ge d.
$$

Apply the image lemma once more to a second-stage block of size $s$.
On any fixed $s$ indices all $2^s$ sign patterns must fit in third-stage
blocks. A block can contain at most one such pattern. Hence

$$
K\ge 2^s\ge s(s-1)=2\binom s2\ge 2d,
$$

a contradiction. Here $2^s\ge s(s-1)$ holds directly for $s=2,3$,
and the right side grows by a factor $(s+1)/(s-1)\le 2$ at each
subsequent step. Sending the exact state at every handoff suffices
for any horizon. ∎

This proof only compares the first three stages. It allows the
receiver of the third message to be replaced later. It also
allows overlapping blocks and arbitrary local history within a
tenure. The conclusion is about the **peak** alphabet size. It does
not say that every message must disclose the full state.

## Exact small examples

| Indices $d$ | One handoff | Two handoffs | Three or more | Fixed widths in bits |
| ---: | ---: | ---: | ---: | :--- |
| 2 | 2 | 4 | 4 | 1, 2, 2 |
| 3 | 2 | 4 | 6 | 1, 2, 3 |
| 4 | 2 | 5 | 8 | 1, 3, 3 |
| 5 | 2 | 6 | 10 | 1, 3, 4 |
| 6 | 2 | 6 | 12 | 1, 3, 4 |

The middle three columns count labels. The four-index example shows
why label count and bit width can give different answers about the
cost of one more handoff.

Here are elementary proofs for the middle column. Strength one
requires $2d$ first-stage labels. Strength at least three requires
at least eight final labels. At strength two the first stage needs
$d$ labels, and a pair of columns needs at least four rows.

* For two or three columns, take the first $d$ columns of the rows
  000, 011, 101, 110. Every pair shows all four patterns.
* For four columns, use five rows. Give each column support
  $\{0,j\}$ for $1\le j\le 4$, meaning exactly those rows contain a
  one in that column. Four rows could give at most three columns.
* For five or six columns, use six rows. Pick $d$ distinct three-element
  supports containing row zero. Two distinct supports intersect, each
  has an element outside the other, and their union has at most five
  elements. Hence all four patterns occur. Five rows could give at
  most four columns.

For the two impossibility assertions, complement columns individually
so each has weight at most two. Every column has weight at least two
because its ones must pair with both values in another column.
The supports are therefore distinct pairwise intersecting two-element
sets. Either they share a common element or they lie in a triangle.
Indeed, given two pairs sharing an element, any pair missing that
element must consist of their two other endpoints, and no fourth pair
can meet all three. The maximum with four or five rows is thus three
or four, respectively. This completes the small cases without a
lookup table of covering-array numbers.

## How much cheaper can two handoffs be?

**Corollary.** As $d$ tends to infinity,

$$
K_2(d)\sim\frac{2d}{\log_2 d}.
$$

**Proof.** Let $t$ attain the minimum. Since singletons work,
$2^t\le A(t,d)\le K_2(d)\le 2d$. The lower bound follows from
$K_2(d)\ge 2d/t\ge 2d/\log_2(2d)$.

For the upper bound, write $L=\log_2 d$ and choose
$t=\lfloor L-4\log_2 L\rfloor$, positive for sufficiently large $d$.
In an array of $N$ independent uniform binary rows, the probability
of missing a specified pattern on specified columns is
$(1-2^{-t})^N\le\exp(-N/2^t)$. The union bound makes the probability
of any missing pattern at most

$$
\binom dt 2^t \exp(-N/2^t)
\le (2d)^t \exp(-N/2^t).
$$

Taking $N=\lceil 2^t(1+t\ln(2d))\rceil$ makes this strictly less
than one. A covering array therefore exists with
$N=O(d/L^2)$ rows. Meanwhile $t/L\to1$ and
$\lceil 2d/t\rceil\sim2d/L$. The construction for two handoffs
gives the matching upper bound. ∎

The two-stage alphabet is a vanishing fraction of the three-stage
alphabet. In bits, the third handoff adds $\log_2\log_2 d+O(1)$
to the minimum common width. The probability argument proves
existence of an exact array. No probability of error is allowed in
the installed protocol.

These results concern this particular family and its declared
information channels. They do not assert a universal three-handoff
threshold for other machines, or historical priority for the methods
or bounds.

## What if the next handoff was not planned?

Keep the previous labels, their semantics, and the commands and side
information already observed. The last service now learns it must be
able to hand off once more. As before, it can remember its entire
tenure, including the incoming label. No earlier owner can be consulted.
This is a different optimization problem from planning the entire
horizon before the first cut.

**Extension theorem.** Let $u$ be the maximum number of actual states
that can occur behind a used label at the old final handoff. The minimum
number of labels at the added handoff is exactly $A(u,d)$.

**Proof.** A blind relay receiving the largest block can encounter
a word that maps that block to any prescribed signed $u$-subset.
The image lemma forces each of these sets into a single new label.
Extending the new label blocks to complete rows gives the covering-array
lower bound. Conversely the service tracks its possible states from its
old label, side reading and commands. This set always has at most $u$
members, with distinct indices. Pick any row of a strength-$u$ array
that agrees with them. The new reader can recover its bit using its
index, and a blind receiver can return zero. ∎

Use **actual reachable states** behind each label here. Merely writing
extra states into an unused corner of a decoding table cannot increase
the lower bound. A protocol that has already discarded its incoming
label or command history might not be extendable at any width.

**After a one-bit first handoff.** Two labels covering $2d$ states
must each carry exactly d possibilities. Hence an added handoff needs
$A(d,d)=2^d$ labels, or **d bits**, for every $d\ge2$. The same holds
at every subsequent stage, because every full row must occur as a
whole block. A d-bit vector works indefinitely. At each index it
records what the answer would be if that were the true index. A blind
service can rotate, exchange and flip these hypothetical answers
without learning the true index. Its uncertainty can make its outgoing
message longer than a complete description of the true state.

For $d=4$, planning two handoffs takes five labels at peak, or three
bits. Fixing the first at one bit instead requires sixteen labels
at the second, or four bits. For $d=1024$, a one-bit first handoff
requires 1,024 bits at the next one. A sender that knows the complete
state can always use eleven bits by naming one of 2,048 states.
The latter figures follow from the proof, not QEMU measurements.

**After the optimal two-handoff plan with three indices.** Any plan
using at most four labels at each of two stages has a first block of
size at least two. Its images include every signed pair, twelve in all.
Each second block covers at most three such pairs. Four blocks suffice
only if each actually contains three states. Thus appending a third
handoff requires eight labels. Planning for three in advance needs
only six at peak. Both numbers round to three bits. The extension
control in the [test report](horizon-tests.md) exhibits all eight
patterns and checks that the enlarged alphabet suffices.

## Next question

[Experiment 47](../quantum/) takes the row of hypothetical answers as
its input. It allows one terminal guess after random blind updates and
compares one bit with one qubit. The zero-error requirement above remains
unchanged.
