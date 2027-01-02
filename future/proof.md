# How many distinctions must survive a replacement?

Free Computation · Experiment 48 · 1 January 2027

[Overview](README.md) · [QEMU methods and evidence](testing.md) · [Interactive examples](https://freecomputation.org/future.html)

## The exact criterion

Fix a deterministic service, its legal inputs, the outputs an observer may see, and the points where it can be replaced. Treat refusals and termination as outputs. A request after termination can be defined to give a fixed refusal. Include any hidden state that can affect the observations. Compare histories at the allowed cuts, including any state of an external device that matters.

For history $h$ let $F_h(w)$ be the entire ordered future output sequence on a finite input word $w$. Two histories are equivalent exactly when $F_h(w)=F_k(w)$ for every such $w$. Let $K$ count the different functions $F_h$. Assume a sender that knows the state, a fixed known service, no other state-dependent information at the receiver, reliable transfer and zero allowed errors. The minimum number of distinct messages is $K$. The minimum fixed binary width is

$$
B=\lceil \log_2 K\rceil.
$$

**Necessity.** If two different functions get the same message, choose a word on which they differ. The receiver has the same inputs in both cases. At the first different required reply it cannot be correct in both. This also rules out a zero-error randomized encoding that gives incompatible histories overlapping message support.

**Sufficiency.** Send the index of the function, or equivalently of a class of states. Run any representative. Equality of future behavior implies equality of the next output for each command. Removing that first output leaves equal future behavior after that command, by applying the definition to all words beginning with it. This invariant allows another export after any number of commands, including zero, provided the replacement rule and cut set still apply. Equality for finite words implies agreement at every finite position of an infinite execution. A client that selects commands from earlier replies sees identical prefixes and so makes identical choices with the same external inputs.

One class needs no bits. An infinite number of classes rules out a uniform finite width. These bounds concern information capacity, independent of encoding time or working storage. For finite machines, refining states by the vector of (reply, next class) for each input until the partition stabilizes computes the classes. For an arbitrary program this criterion is not a general algorithm for computing its minimum.

If both parties know the cut, restrict the histories to that cut. If a receiver also has a journal, disk or trusted clock, specify what it can read and who knows it. Different receiver contexts can require the [coloring or block-cover analysis](../continuity/theory.md) of Experiments 44–45. A variable-length message, a readable old process or encoded timing can change the information budget.

## The Theseus instance

We use the [exchange transition](../equivalence/model.rs) and the [relay arithmetic](../relay/README.md). A fresh run starts at $g=s=c=0$. A request supplies any 32-bit word $x$ and bit $b$. Let $R$ rotate a word left by five. Using the old generation on the right,

$$
s'=R(s)\mathbin{\oplus}((x+g)\bmod 2^{32}),\qquad
c'=(c+1+b)\bmod 8,\qquad g'=g+1.
$$

The arithmetic interpreter executes 40 instructions for each of the first 100 requests, then three on request 101. Its registers depend only on the generation. The low bit of the raw device state is immaterial because the next cursor update depends only on its sector. We export after any $g=1,\ldots,100$. There are $h=101-g$ further replies. Every profile reports halt on the last request. The profile is fixed before the run. Only responses **after future requests** count. Past responses, the handoff label and internal test commands are outside the application interface.

For fixed $g$, $c=(g+j)\bmod8$ where $j$ counts prior one commands. Exactly $m_g=\min(g+1,8)$ different cursors occur. Each is compatible with all $2^{32}$ streams. Choose the command bits for the cursor and vary the final word in the prefix. Addition by a known constant and XOR with a known word are bijections.

Distinct generations are distinguishable by the first halt, even if all data replies coincide. When the receiver lacks the cut number we therefore **sum** class counts over the 100 cuts and round the logarithm only once. When it knows $g$, use only the corresponding row of the sum.

## Full reports and a one-bit predicate

**Full** returns generation, executed instruction count, program counter, halt, four registers, stream and cursor. For fixed $g$, a common next request permutes $(s,c)$, so any two different pairs give different next reports. Conversely the pair and $g$ determine the entire future. There are $m_g\,2^{32}$ classes. This agrees with the earlier [full-report result](../equivalence/) under this post-request interface.

**Match** returns halt and a single data bit indicating whether $s'=2^{c'}$. This is a deliberately chosen equality test. The same class count is necessary, even with only one request left.

For a fixed $g,s,c$, each possible $b$ has exactly one input word $x_b$ that returns yes. Put $y_b=(x_b+g)\bmod 2^{32}$. Then

$$
y_b=R(s)\oplus 2^{(c+1+b)\bmod8}.
$$

The two set positions of $y_0\oplus y_1$ are consecutive on the eight-position ring. Each of its eight edges has a unique starting position in the forward direction, including the edge from 7 to 0. This determines $c$. Either equation now determines $R(s)$ and hence $s$. If two states gave identical replies to every next request, the two successful words would agree and the states would be equal. These are alternative possible requests. A single run need not reveal the state.

For example at $g=100$ with $s=0$, cursors 7 and 0 give yes at $x+g$ equal to 1 and 2 respectively when $b=0$. Sending $x=2^{32}-99$ distinguishes them on the last request. A test stream that misses every successful word would give a misleading appearance of equivalence.

## Four views that can discard state

At the same cut, two streams differing by $\Delta$ differ by $R^t(\Delta)$ after $t$ identical future requests. The common input terms cancel under XOR even though the generation enters through integer addition. For a binary linear readout $L$, equivalence at this cut is exactly membership of the difference in the kernel of the matrix with rows $LR,LR^2,\ldots,LR^h$ over the two-element field. Rank $r$ gives $2^r$ possible signatures because all initial streams are reachable. These four views ignore the cursor.

* **Low** reports bit 0. Each step reads a different original position $(-5t)\bmod32$ until step 32, since 5 is coprime to 32. The rank is $\min(h,32)$.
* **Fold** reports bit 0 XOR bit 16. Each row is the XOR of an opposite pair. The first 16 rows use disjoint pairs, then repeat. The rank is $\min(h,16)$.
* **Parity** reports the XOR of all stream bits. Rotation preserves parity, so every row is identical and nonzero. The rank is one.
* **Stop** reports only the halt indicator. The stream rank is zero.

A concrete boundary case is $\Delta=1$ for Low. Bit 0 returns to position 0 for the first time on step 32. At cut 69 it changes the last reply. At cut 70 only 31 requests remain, so **every common suffix** gives identical replies. Fold has the corresponding boundary at cuts 85 and 86. These paired histories are reachable by keeping the stream zero with $x=-g$ modulo $2^{32}$, then choosing the last prefix word to leave zero or one.

## Exact widths and a code attaining them

| View (halt always included) | Classes at known $g$ | Classes if $g$ is unknown | Fixed bits if unknown |
|---|---:|---:|---:|
| Full | $m_g 2^{32}$ | 3,345,779,523,584 | 42 |
| Match | $m_g 2^{32}$ | 3,345,779,523,584 | 42 |
| Low | $2^{\min(h,32)}$ | 300,647,710,718 | 39 |
| Fold | $2^{\min(h,16)}$ | 5,636,094 | 23 |
| Parity | 2 | 200 | 8 |
| Stop | 1 | 100 | 7 |

For Full and Match, $\sum_g m_g=779$. For the other views, set $D$ to 32, 16, 1 or 0 respectively. Summing $2^{\min(h,D)}$ for $h=1,\ldots,100$ gives $(102-D)2^D-2$, including the case $D=0$.

Let $N_g$ be the known-cut count. Start generation $g$ at offset $\sum_{k<g} N_k$ over active cuts. Add a local index in $[0,N_g)$.

* Full and Match use $((c-g)\bmod8)2^{32}+s$.
* Low and Fold pack the first $\min(h,D)$ values of $L(R^t s)$ in order, starting at bit zero with $t=1$. These are contributions from the old stream only. No future requests are needed to compute them.
* Parity uses the old stream parity. Stop uses zero.

Find the interval containing the received rank. Restore its generation and reconstruct the deterministic arithmetic state. For Low, set the named positions and clear all others. For Fold, set one member per named pair to the requested XOR and clear the partner. Parity can use a representative with just that parity. An irrelevant cursor can be $g\bmod8$. All representatives so constructed are reachable. The proof above guarantees the same future replies and the same later ranks for this view. Out-of-range ranks are rejected. The code supplies no protection against a changed rank that remains legal.

## Relation to prior work

The general principle is classical state minimization. See [Berkeley CS150 on state equivalence](https://people.eecs.berkeley.edu/~newton/Classes/CS150sp98/lectures/week8_1/week8_1.pdf) and [Stanford EE263 on observability](https://ee263.stanford.edu/lectures/observ.pdf). The linear argument here uses binary arithmetic and begins with the first post-request output. Match uses a separate nonlinear argument. [Experiment 43](../relay/journal.md) distinguished historical records from future replies. [Experiment 47](../quantum/) optimized one guess with error allowed. Here each declared future response must be exactly right. The contribution is the six concrete counts, executable codecs, separating examples and cross-kernel checks. We make no priority claim.
