# The signed-permutation relay

Free Computation · Experiment 47 · 1 January 2027

[Overview and reproduction](./README.md) · [Circuit generator](./theseus_qubit.py) · [Software checks](./independent.py) · [Experiment 46](../continuity/horizon.md)

A sender knows three answers. Several relays independently reorder and flip those answers. Each relay sees only its own update and the incoming message. How accurately can a final reader recover one randomly chosen answer?

With two relays, the best classical bit has mean success probability $7/12$ (58.3333%). The best ideal qubit has mean success probability $1/2+1/(3\sqrt{3})$ (69.2450%). Certainty requires eight distinguishable messages in either model. The advantage concerns a single guess with an allowed error.

## What changed from Experiment 46

[Experiment 46](../continuity/horizon.md) starts with a true state $(i,b)$ among $2d$ possibilities. It requires exact replies under arbitrary service choices and commands. Its extension theorem explains how a blind relay can end up tracking a complete row of $d$ hypothetical answers after an earlier one-bit handoff.

Here the **row itself** is the input. Every intermediate service is blind, every update is random, and the reader makes one terminal guess. We count $r$ relays and $r+1$ message links. Experiment 46 counts handoffs. The results below leave its exact bounds unchanged.

## Game and assumptions

Fix $d$ and a nonnegative integer $r$ in advance. Write bit zero as $+1$ and bit one as $-1$.

1. The initial word $x^{(0)}$ is uniform on $\{-1,+1\}^d$. The sender encodes it in one message.
2. Relay $t$ receives its message and a uniform signed permutation matrix $M_t$. Each row and column has exactly one nonzero entry, equal to $+1$ or $-1$. The true word becomes $x^{(t)}=M_t x^{(t-1)}$. The relay sends one new message. It need not know the word.
3. The reader receives the last message and an index $j$ uniform on $0,\ldots,d-1$. Its answer $g\in\{-1,+1\}$ scores one if $g=x^{(r)}_j$ and zero otherwise.

The word, all updates and the query are mutually independent. For $d=3$ each of the 48 effects has equal weight. Sampling random commands of some fixed length need not give this distribution.

Each link carries either one classical bit throughout the game or one qubit throughout. Each party knows the stage and horizon. Private randomness and shared classical randomness independent of the inputs are allowed. We exclude prior shared entanglement, feedback, earlier transcripts, retained systems accessible to another stage, timing channels, extra flags and discarded trials. Local quantum operations may use fresh ancillas. After tracing out everything kept locally, each relay implements a completely positive trace-preserving (CPTP) map on the carrier.

Fixing all shared coins gives a protocol with the same input distribution. An average over coins cannot beat the best conditional protocol. Thus we work at fixed shared coins. Every current word remains uniform, including conditional on any particular list of preceding updates.

## Three-index theorem

Let $p_C(r)$ and $p_Q(r)$ be the maximum mean scores with a bit and a qubit respectively. For integers $k\geq 0$,

$$
p_C(2k)=\frac12+\frac{1}{4\cdot 3^k},
\qquad
p_C(2k+1)=\frac12+\frac{1}{6\cdot 3^k}.
$$

$$
p_Q(r)=\frac12+\frac{1}{2\sqrt{3}}\left(\frac23\right)^{r/2}.
$$

| Relays | Links | One bit | One ideal qubit |
| ---: | ---: | ---: | ---: |
| 0 | 1 | 75.0000% | 78.8675% |
| 1 | 2 | 66.6667% | 73.5702% |
| 2 | 3 | 58.3333% | 69.2450% |
| 3 | 4 | 55.5556% | 65.7135% |
| 4 | 5 | 52.7778% | 62.8300% |

Both scores tend to $1/2$. The ratio of the gains over a fair guess grows, while the absolute difference between the scores tends to zero.

## Classical upper bound and construction

### What the reader can use

Let $c\in\{-1,+1\}$ be the message and $x$ the current word. Define the column vector $v=\mathbb E[cx]$. For any query $j$, the reader's mean output conditional on $c$ has the form $\alpha_j c+\beta_j$ with $|\alpha_j|\leq 1$. The constant term contributes nothing to $\mathbb E[g x_j]$ by uniformity. Choosing whether to repeat or negate the bit separately for each query gives the optimum

$$
p(v)=\frac12+\frac{\lVert v\rVert_1}{6}.
$$

### Which correlations are possible

Write $E=\{\pm e_0,\pm e_1,\pm e_2\}$ for the signed coordinate axes and $S=\{-1,+1\}^3$ for the sign triples. A scalar times a set scales all its members. Define

$$
P=\operatorname{conv}(E\cup S/2),
\qquad Q=\operatorname{conv}(E/2\cup S/3).
$$

The initial reachable hull is $P$. To see this, write $f(x)=\mathbb E[c\mid x]$. Pair each word with its negative and let $U$ be the four words whose first sign is positive. Then

$$
v=\frac14\sum_{u\in U}a_u u,
\qquad a_u=\frac{f(u)-f(-u)}2\in[-1,1].
$$

All choices of the four coefficients are independent. Their 16 endpoint assignments give the six elements of $E$, the eight elements of $S/2$, and zero twice. In particular, sending one coordinate realizes an axis. Sending a signed majority realizes a half-sized sign triple.

At a relay the conditional mean output has the form $a_M c+b_M$, where $|a_M|\leq 1$. The offset drops out because the incoming word has mean zero and is independent of the fresh update. Every allowed slope can be realized by randomly repeating or negating the bit. Hence the possible next correlations from a fixed vector are

$$
T(v)=\{\mathbb E_M[a_M Mv]\ \big|\ -1\leq a_M\leq1\}.
$$

For a set $K$, let $\mathcal T(K)$ be the convex hull of the union of $T(v)$ over $v\in K$. For fixed slopes the map is linear, so it suffices to apply it to vertices. Convexification does not increase the optimum of the final convex norm over the generating points.

Two images determine the entire recurrence.

* $T(e_i)=[-1/3,1/3]^3$. A signed axis reaches each coordinate with probability $1/3$. The relay can set the slope independently for each image and compensate its sign.
* $T(s)=P$ for $s\in S$. The vector $Ms$ is uniform on $S$. Averaging slopes conditional on each image gives exactly the same choices as the initial encoding calculation.

Therefore

$$
\begin{aligned}
\mathcal T(P)&=\operatorname{conv}\big([-1/3,1/3]^3\cup P/2\big)=Q,\\
\mathcal T(Q)&=\operatorname{conv}\big([-1/6,1/6]^3\cup P/3\big)=P/3.
\end{aligned}
$$

In the first line the corners $S/4$ of the smaller cube are already inside the larger cube. In the second line the smaller cube has corners $S/6$ already in $P/3$. Homogeneity now gives the hulls $P/3^k$ and $Q/3^k$ at even and odd horizons. Their maximum one-norms are $(3/2)/3^k$ and $1/3^k$. Substitution proves the classical upper bounds.

### Attaining the bounds

Start with the majority of the three signs for even $r$, or the first sign for odd $r$. Alternate these operations, beginning with the one corresponding to the initial correlation.

* For a correlation $v=t(1,1,1)^\top$, multiply the message by the nonzero sign in row zero of $M$. The new correlation is $t e_0$.
* For $v=t e_0$, multiply by the nonzero sign in column zero of $M$. The new correlation is $t(1,1,1)^\top/3$.

The final reader simply repeats the bit. The rules depend only on the stage, the incoming bit and the local update.

## Quantum upper bound

Order the Pauli axes as $(Z,X,Y)$, a right-handed permutation of the usual order. A qubit state has Bloch vector $s\in\mathbb R^3$ of length at most one. The relevant matrix is

$$
V=\mathbb E[sx^\top].
$$

Column $j$ records the correlation of each Bloch coordinate with answer $j$. We write $\lVert \cdot\rVert_F$ for the Frobenius norm.

### Initial encoding and final measurement

The functions $x_j$ are orthonormal under the uniform distribution. Bessel's inequality applied to each component of the mean encoded Bloch vector gives

$$
\lVert V_0\rVert_F^2
=\sum_{i,j}\big(\mathbb E[s_i x_j]\big)^2
\leq \mathbb E\lVert s\rVert_2^2\leq1.
$$

A binary measurement has mean output $\alpha_j+w_j^\top s$. Its observable has spectrum in $[-1,1]$, so $\lVert w_j\rVert_2\leq1$. The constant term vanishes from the score. By Cauchy–Schwarz,

$$
p-\frac12
\leq \frac16\sum_j\lVert V e_j\rVert_2
\leq \frac{\lVert V\rVert_F}{2\sqrt{3}}.
$$

### One relay contracts the correlation

Write the Bloch action of the channel for update $M$ as $s\mapsto A_M s+t_M$. Independence and zero mean of the incoming word give

$$
V'=\mathbb E_M[A_M V M^\top]
   =\mathbb E_M[D_M V M^\top],
\qquad D_M=\frac{A_M-A_{-M}}2.
$$

The second equality pairs equally likely $M$ and $-M$. The following estimate is where complete positivity enters.

**Channel difference bound.** For any two qubit channels with affine data $(A,t)$ and $(B,u)$, their normalized Choi matrices $J_A,J_B$ are density operators. Indeed, use the channel on the first half of the unit vector $(|00\rangle+|11\rangle)/\sqrt2$. In the Pauli basis,

$$
J_A=\frac14\left(I\otimes I
+\sum_i t_i\sigma_i\otimes I
+\sum_{i,j} A_{ij}\sigma_i\otimes\sigma_j^\top\right).
$$

Pauli orthogonality gives

$$
\lVert A-B\rVert_F^2+\lVert t-u\rVert_2^2
=4\operatorname{Tr}\big[(J_A-J_B)^2\big]\leq8.
$$

Each purity is at most one and $\operatorname{Tr}(J_A J_B)\geq0$. In particular $\lVert D_M\rVert_F\leq\sqrt2$. This includes nonunitary channels and arbitrary local measurements followed by preparation.

**Signed-permutation average.** For any real $3\times3$ matrix $H$, independent signs cancel the off-diagonal terms and a uniform permutation averages the diagonal. Consequently

$$
\mathbb E[M H M^\top]=\frac{\operatorname{Tr}(H)}3 I.
$$

For a test matrix $W$ with $\lVert W\rVert_F=1$, use $H=V^\top V$. Cyclicity of the trace and Cauchy–Schwarz give

$$
\begin{aligned}
|\langle W,V'\rangle_F|
&=|\mathbb E_M\langle D_M,W M V^\top\rangle_F|\\
&\leq\sqrt{2}\left(\mathbb E_M\lVert W M V^\top\rVert_F^2\right)^{1/2}\\
&=\sqrt{\frac23}\,\lVert V\rVert_F.
\end{aligned}
$$

Taking the supremum over $W$ proves $\lVert V'\rVert_F\leq\sqrt{2/3}\,\lVert V\rVert_F$. Iterating and using the initial and final bounds proves the quantum inequality.

## Quantum construction attaining equality

Let $L=\operatorname{diag}(1,1,0)$ and $D=\operatorname{diag}(1,1,\det M)$. The latter depends on the current update only. For even $r$ prepare $s=x/\sqrt3$. For odd $r$ prepare $s=Lx/\sqrt2$. Both have unit length. Their correlation matrices are respectively $I/\sqrt3$ and $L/\sqrt2$.

Alternate the following two steps, starting from the specified matrix type.

* **From the cube.** For $V=tI$, rotate by $DM$. Then $V'=t\mathbb E[D]=tL$.
* **From the square.** For $V=tL$, rotate by $MD$. Since $DL=L$, the result is $V'=t\mathbb E[M L M^\top]=(2t/3)I$.

Both rotations have determinant $+1$ and are realizable by qubit unitaries. In either step the Frobenius norm shrinks by exactly $\sqrt{2/3}$. The terms *cube* and *square* describe the correlation matrices. Individual pure states need not lose a coordinate during a rotation.

At the fixed horizon the final matrix is a positive multiple of $I$. All column lengths agree. Measuring the requested Pauli axis attains equality in the reader bound. A particular trial may have a reversed sign on a corrected axis. The theorem concerns the average over all inputs, updates and queries.

## Why the same answer can have different odds

The optimum is an average over the specified distribution. The following example concerns the particular deterministic choice of gates above. It is not a bound on the worst input of every possible protocol.

Start with `000`, take the first update to be the identity and ask about position 2 (zero-based). With two identity updates the initial Bloch vector $(1,1,1)/\sqrt3$ is unchanged. If the second update swaps positions 0 and 1, its determinant is $-1$. The implemented rotation $MD$ swaps the first two coordinates and reverses the last. The final vector is $(1,1,-1)/\sqrt3$. Both target words remain `000`. Measuring $Y$ now returns zero with probability $(1-1/\sqrt3)/2$ instead of $(1+1/\sqrt3)/2$. The fixed majority-based classical rule answers zero in both cases.

The [gate interpreter](independent.py) checks each example and the complete histogram. Generate the two circuits with

```sh
python3 theseus_qubit.py --chain-qasm 000 2 '' ''
python3 theseus_qubit.py --chain-qasm 000 2 '' S
```

The backward axis calculation in the dephasing section gives a negative sign exactly when the middle axis is $Y$ and the two determinants differ. The axis has probability $1/3$ and the determinants disagree with conditional probability $1/2$. Thus 9,216 of the 55,296 inputs have the lower success probability and 46,080 have the higher one. Weighting them by $1/6$ and $5/6$ gives $1/2+1/(3\sqrt3)$. These are conditional probabilities, not counts of observed errors.

## Two indices

For $d=2$ the classical initial hull is the diamond $P_2=\operatorname{conv}\{\pm e_0,\pm e_1\}$. Pairing the four words with their negatives proves this as above. A uniform signed permutation sends the diamond to the box $[-1/2,1/2]^2$ under the relay hull map. Each box corner is a sign pair divided by two, so its next image is $P_2/2$. The reader gain is now $\lVert v\rVert_1/4$. It follows that

$$
p_{C,2}(r)=\frac12+\frac{1}{4\cdot 2^{\lfloor r/2\rfloor}}.
$$

For a qubit use the square $s=(x_0,x_1,0)^\top/\sqrt2$. Every two-dimensional signed permutation extends to the proper three-dimensional rotation $\operatorname{diag}(M,\det M)$. The unused third axis absorbs the determinant correction. The reader measures $Z$ or $X$ and attains

$$
p_{Q,2}(r)=\frac12+\frac{1}{2\sqrt2}
$$

for **every** finite update sequence. For optimality one may give the reader the entire list of updates and the original qubit. The reader could simulate all intervening channels, and the requested answer reduces to a uniformly random original coordinate with a known sign. The same initial and final norm bounds with two columns give the claimed ceiling.

Complete $Z$ dephasing immediately before that reader preserves the $Z$ answer and makes the $X$ answer a fair guess. The fixed square strategy then scores $1/2+1/(4\sqrt2)$, about 67.6777%.

## Zero error at any horizon

Fix a link and common earlier updates. Every one of the $2^d$ current words is possible. For any two distinct words, fix common future updates. Their images remain distinct because each update is a bijection. Some query must therefore distinguish them with certainty. The query can depend on the pair.

Pull that query's measurement back through the common future channels. Its effect $F$ satisfies $0\leq F\leq I$ and must have expectation one on one message and zero on the other. Their supports lie in the eigenvalue-one and eigenvalue-zero subspaces of $F$, respectively. Thus **every pair of supports is orthogonal**. The classical counterpart is disjoint support. Independent shared coins cannot evade the argument because there are finitely many positive-probability input cases at a fixed horizon, so a zero-error protocol succeeds on all of them for almost every shared seed.

At least $2^d$ classical symbols or Hilbert-space dimensions are necessary at every link. A word basis of that size suffices since all updates permute it. The exact cost is $d$ bits or $d$ qubits, under the stated resource assumptions.

## Two-relay dephasing control

Keep the optimal three-index circuit fixed. On the sender-to-first, middle and final links, multiply the transverse Bloch components $X,Y$ by $a,b,c$ respectively, with each factor in $[0,1]$. The $Z$ component is unchanged. Zero means complete dephasing in the $Z$ basis and one means no change.

Trace the requested axis backwards through both signed rotations. The initial, middle and final unsigned axes are independently uniform because the query and both permutations are independently uniform. On the middle $Y$ axis the sign relative to the true answer is $\det(M_1)\det(M_2)$, which averages to zero conditional on the unsigned path. On either other middle axis the sign is correct. Thus the three averaged factors are $(1+2a)/3$, $(1+b)/3$ and $(1+2c)/3$. Multiplying by the initial coordinate gain gives

$$
p(a,b,c)=\frac12+\frac{(1+2a)(1+b)(1+2c)}{54\sqrt3}.
$$

| Control | $(a,b,c)$ | Mean score |
| --- | --- | ---: |
| Ideal | $(1,1,1)$ | 69.245009% |
| Dephase the middle link | $(1,0,1)$ | 59.622504% |
| Dephase the final link | $(1,1,0)$ | 56.415003% |
| Dephase every link | $(0,0,0)$ | 51.069167% |

Middle-only dephasing still leaves two coherent outer links. Its score can therefore exceed the all-classical optimum $7/12$. When every link is completely dephased, an optimized protocol could instead send the classical strategy in the $Z$ basis and attain $7/12$.

With equal retention $\lambda$ on each link the displayed circuit beats $7/12$ exactly when $(1+2\lambda)^2(1+\lambda)>9\sqrt3/2$. The threshold is approximately $0.602649148$. This comparison assumes the specified noise and unchanged encoding, gates and readout. It is not a general threshold for noisy devices.

## What the score can establish

A device that emits a binary outcome may have many internal states. For example, four classical states $(z,x)\in\{-1,+1\}^2$ can mimic a simple phase demonstration. Prepare $x$ with the selected phase sign and $z$ as a fair coin. Reading $z$ alone gives an identical distribution for both preparations. Swapping the two coordinates and then reading $z$ distinguishes them perfectly. That restricted test by itself cannot certify a quantum carrier.

The relay bounds restrict the entire message at every link. A measured violation of the bit bound would require checking the isolation, dimension, uniformity and sampling assumptions before attributing it to quantum dynamics. A classical computer evaluating the circuit equations does not establish quantum behavior in the computer's own memory.

## Reproduction and related work

Run `python3 independent.py --all-qasm` beside `theseus_qubit.py`. The [second software implementation](./independent.py) constructs the action of the commands on integer words, checks the exact classical hulls through eight relays, and reads all 55,296 two-relay circuit exports. It compares amplitude calculations with backward Pauli propagation and checks the dephasing law on a grid of 125 parameter triples. This is an internal check of implementation. It uses the same circuit generator as the reference, with a separate interpreter and a separate calculation of the target. The proofs cover all fixed finite horizons.

The square and cube encodings belong to the established literature on quantum random access codes. Distributed versions also precede this analysis. The derivation here concerns the particular distribution, channel budget and relay rules above. No historical priority is claimed.

* Andris Ambainis, Debbie Leung, Laura Mančinska and Māris Ozols, [Quantum Random Access Codes with Shared Randomness](https://arxiv.org/abs/0810.2937), 2008, revised 2009. The paper treats shared randomness and optimal two- and three-bit one-qubit codes.
* Alley Hameedi, Debashis Saha, Piotr Mironowicz, Marcin Pawłowski and Mohamed Bourennane, [Complementarity between entanglement-assisted and quantum distributed random access code](https://arxiv.org/abs/1701.08713), *Physical Review A* **95**, 052345 (2017). The authors study distributed three-to-one tasks and report a physical implementation.
