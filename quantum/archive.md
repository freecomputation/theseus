# Experiment 47 · What a later gate reveals

**Exploratory comparison of other circuits.** We selected sequences after inspecting the published gate-set tomography data of [Blume-Kohout et al.](https://doi.org/10.1038/ncomms14485). Four of the five runs have condensed files that give a single entry for each selected sequence. The earlier training file contains duplicates. Each circuit used fresh preparations of a trapped ytterbium ion and a final fluorescence measurement. There was no halfway readout. The authors changed traps and calibration across runs and reported drift.

The difference in observed rates of `1` for the two sequences below was **0.2597 percentage points** for a direct readout and **98.7013 points** with an additional Y rotation. This is a difference between endpoint frequencies. It measures neither guessing accuracy nor the performance of Experiment 47.

## Hold the gates fixed and change their order

Read the sequences left to right. The ion starts in `|0⟩`. The gates `Gx` and `Gy` rotate by π/2 about X and Y respectively. The authors' `plus` column counts outcomes labeled `1` in the computational basis.

- A applies `Gy Gx Gx`. Ideally the first gate prepares +X, which the two X rotations leave unchanged.
- B applies `Gx Gx Gy`. Ideally the first two gates take +Z to −Z and the Y rotation prepares −X.

A direct Z measurement gives equal probabilities on either ideal state. A final `Gy` takes +X to −Z and −X to +Z, making the two histories distinguishable. A final `Gx` leaves each on its original X axis.

Each pair below gives the observed counts for A and B, in that order. Each count has the denominator in the final column.

| Run | Stop after three gates | Append Gy | Append Gx | Shots per circuit |
|---|---:|---:|---:|---:|
| 2014-12-02 | 139, 137 | 279, 1 | 148, 148 | 280 |
| 2015-02-09 | 145, 150 | 295, 0 | 129, 130 | 300 |
| 2015-03-02 | 74, 67 | 138, 0 | 72, 64 | 140 |
| 2015-03-30 | 21, 27 | 49, 0 | 21, 25 | 50 |
| **Pooled** | **379, 381** | **761, 1** | **370, 367** | **770** |

The pooled rates describe these shots. Small observed gaps do not establish equality of the underlying probabilities.

A shorter example appears in the March 30 data. One and three applications of `Gy` each returned 28 ones in 50 shots. With one more `Gy`, the two circuits returned 50 and 0 ones respectively. This compares four separate circuits. Measuring halfway and then resuming would be a different experiment.

## Why a binary outcome cannot identify the carrier

There is a simple counterexample. A classical machine can hold one of six labels, +X, −X, +Y, −Y, +Z or −Z. Start at +Z. An X quarter turn cycles +Y → +Z → −Y → −Z → +Y and fixes ±X. A Y quarter turn cycles +Z → +X → −Z → −X → +Z and fixes ±Y. Return one at −Z, zero at +Z and a fair coin for any other label.

[The control in ion.py](ion.py) compares these transitions with ideal complex amplitudes for every selected sequence. The two predictions agree exactly. This model uses more than one bit of internal memory. It explains the ideal pattern without fitting noisy counts and lies outside the one-bit relay budget. Binary detector output alone puts no such limit on the hidden state.

## Test a classical model with two states

Fix the initial distribution and readout rule across circuit lengths. Model each turn by the same two-state stochastic transition. Write $p_n$ for the probability of a one after $n$ turns. If the probabilities of moving between the two states are $u$ and $v$, the nontrivial eigenvalue is $\lambda=1-u-v$ in $[-1,1]$. The signed deviation from the stationary probability scales by $\lambda$ per step, so

$$
p_n=c+b\lambda^n, \qquad |b|\le 1, \qquad
|p_2-p_4|=|b|\lambda^2(1-\lambda^2)\le 1/4.
$$

Here $c$ is the stationary readout probability and $b=p_0-c$. An identity transition gives a constant readout. The same bound holds if a random variable selects a model before each trial, provided its distribution is independent of circuit length. Average the conditional differences and apply the triangle inequality.

| Repeated gate | Ones after 1, 2, 3, 4 turns out of 770 each | Absolute gap, 2 vs 4 |
|---|---|---:|
| Gx | 392, 762, 342, 5 | 98.311688% |
| Gy | 372, 756, 385, 4 | 97.662338% |

The 25% bound applies to model probabilities. The table gives sample frequencies. The discrepancy concerns this specific model. A classical four-state counter can reproduce the ideal same-axis pattern by advancing modulo four and reporting a one with probabilities 0, ½, 1, ½. A changing controller or a clock can also supply state outside the model.

## Supplementary bound for three classical states

For the same fixed preparation and readout, let $T$ be any three-state row-stochastic matrix used on every turn. Write $p_n=\mu T^n r$, with initial row distribution $\mu$ and column of readout probabilities $r$. Consider the contrast

$$
W=-p_0+3p_2-3p_4+p_6.
$$

The eigenvalues of $T$ are $1,u,v$, with $|u|,|v|\le 1$. Put $s=u+v=\operatorname{tr}(T)-1\in[-1,2]$ and $t=uv$. Both are real even for a complex conjugate pair. For $S=T^2$ and $\alpha=u^2+v^2=s^2-2t$, Cayley–Hamilton gives

$$
(S-I)(S^2-\alpha S+t^2 I)=0.
$$

Multiplying by $\mu$ and $r$ gives $p_6-p_4=\alpha(p_4-p_2)-t^2(p_2-p_0)$. No diagonalizability assumption is needed. Since $|t|\le 1$, $\alpha\le 2$ and each difference lies in $[-1,1]$,

$$
\begin{aligned}
W&=(1-t^2)(p_2-p_0)+(2-\alpha)(p_2-p_4)\\
 &\le 3-t^2-\alpha=4-\big[(1-t)^2+s^2\big].
\end{aligned}
$$

Nonnegative entries imply $\operatorname{tr}(T^2)\ge\sum_k T_{kk}^2\ge(\operatorname{tr}T)^2/3$. Substituting $1+s^2-2t\ge(1+s)^2/3$ yields $t\le(1-s+s^2)/3\le1$ on the stated interval. We may therefore square the nonnegative lower bound on $1-t$ to obtain

$$
\begin{aligned}
9\big[(1-t)^2+s^2\big]&\ge(2+s-s^2)^2+9s^2\\
&=(s^2-s)^2+5(s+2/5)^2+16/5.
\end{aligned}
$$

Thus $W\le 4-16/45=164/45\approx3.644444$. This upper bound also holds for mixtures whose weights are independent of circuit length because $W$ is linear in the probabilities. We make no claim that the bound is tight.

| Axis | Pooled ones at 0, 2, 4, 6 turns out of 770 each | Observed contrast |
|---|---|---:|
| X | 8, 762, 5, 751 | 3014/770 = 3.914286 |
| Y | 8, 756, 4, 760 | 3008/770 = 3.906494 |

These comparisons are exploratory. We selected circuit families after inspecting the archive. Inferring a population discrepancy requires comparable sampling across lengths, accounting for drift, dependence and selection. A confirmatory experiment would fix the contrasts in advance, randomize the length across trials, hold preparation and readout fixed and record trials in time order. The observed contrasts alone cannot exclude an unrestricted classical explanation.

## Replay the four-party modulo-four game

[Galvão, equations 1–4](https://arxiv.org/pdf/quant-ph/0106121) considers a separate communication problem. Four parties receive one digit each, uniformly sampled from the 128 tuples in $\{0,1,2,3\}^4$ whose sum $S$ is even. Each party sees only its own digit and any incoming message. One bit passes along each of three successive links. The last party must return 1 if $S$ is 2 modulo 4, and 0 otherwise.

**Why 75% is optimal with one classical bit per link.** Fix any shared or private randomness independent of the inputs. Represent messages as signs. For each local digit $d$, a relay or the final decision maps an incoming sign $m$ to $a(d)+b(d)m$, where $b(d)$ is −1, 0 or 1. In the expanded final sign, every term containing an offset omits the first digit. Such terms have zero correlation with the target because adding 2 modulo 4 to the first digit reverses the answer and preserves the promise.

The remaining term is a product of four local functions $f_j$ bounded by 1, the first sign and three slopes. The target sign is the real part of $i^S$, which vanishes for odd sums. The success bias therefore satisfies

$$
2P_{\mathrm{win}}-1 =
\frac{1}{128}\operatorname{Re}
\prod_{j=1}^4\left(\sum_{d=0}^3 f_j(d)i^d\right)
\le  \frac{(2\sqrt{2})^4}{128}=\frac12.
$$

Each factor has real and imaginary parts between −2 and 2. Two factors of $2+2i$ and two of $2-2i$ attain the bound using sign functions. Randomization preserves it.

A qubit initialized in `|0⟩` can accumulate each digit as that many quarter turns about one fixed transverse axis. An ideal final Z measurement gives the answer with certainty. For a retrospective score, weight the seven measured circuit lengths 0, 2, 4, 6, 8, 10 and 12 by their respective input multiplicities 1, 10, 31, 44, 31, 10 and 1 divided by 128. Score the observed ones for totals 2 modulo 4 and the zeros otherwise.

| Run | X-axis replay | Y-axis replay | Shots per source circuit |
|---|---:|---:|---:|
| 2014-12-02 | 98.61607% | 99.29688% | 280 |
| 2015-02-09 | 98.26302% | 99.12240% | 300 |
| 2015-03-02 | 99.08482% | 99.29688% | 140 |
| 2015-03-30 | 100.00000% | 97.14062% | 50 |

**The archive contains complete gate sequences.** The original controller knew the whole sequence. No experiment enforced separate parties, private inputs or a communication limit. The scores estimate the behavior of the rotation sequence only. They cannot certify an experimental communication advantage. Input multiplicities add no shots. Both axes share the zero-length circuit and some rows also appear in the earlier comparisons.

## Reproduce the analysis

Run `python3 ion.py` from this directory. [ion.py](ion.py) reads [data/ion.csv](data/ion.csv) offline. The CSV records each source filename, one-based line number, gate expression, plus count and total. It contains 23 distinct rows from each of the four condensed files in the [authors' analysis notebook](https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674/blob/fc939f90f7a2b32a20aec34f36465259f38837a3/AnalysisNotebooks/ExperimentalDataToResultsObjs.ipynb). Their earlier training file uses a different sequence list and includes duplicate entries.

- [December 2, 2014](https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674/blob/fc939f90f7a2b32a20aec34f36465259f38837a3/ExperimentalData/2014_12_02-GSTCompensatedDrift_randomized_condensed.txt)
- [February 9, 2015](https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674/blob/fc939f90f7a2b32a20aec34f36465259f38837a3/ExperimentalData/2015_02_09-GSTCompensatedDrift_condensed.txt)
- [March 2, 2015](https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674/blob/fc939f90f7a2b32a20aec34f36465259f38837a3/ExperimentalData/2015_03_02-GST_condensed.txt)
- [March 30, 2015](https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674/blob/fc939f90f7a2b32a20aec34f36465259f38837a3/ExperimentalData/2015_03_30-GST_BB1_XYXY_8192_condensed.txt)

To check all 92 rows against the pinned source files, run these commands in a directory containing `ion.py` and `data/ion.csv`.

```sh
git clone --no-checkout https://github.com/pyGSTio/supplemental-info-arXiv-1605.07674.git ion-source
git -C ion-source checkout --detach fc939f90f7a2b32a20aec34f36465259f38837a3
python3 ion.py --verify ion-source
```
