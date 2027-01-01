# The Mathematics of Computational Continuity

**Free Computation** · 1 January 2027 · Research preprint · 53 pages

[Read the paper](continuity.pdf) · [Direct PDF](https://freecomputation.org/papers/continuity.pdf) · [Research index](https://freecomputation.org/#research) · [SHA-256](continuity.pdf.sha256)

Two executions can finish with the same sum and disagree on every report after a handoff.
What information has to survive for the next machine to answer correctly?
We count the histories that a future observer can distinguish, given what the receiver already knows.
Then we test whether the representation derived from that count works in running kernels.

| Pages | Question | Evidence |
| --- | --- | --- |
| 3–13 | When is coordination necessary and how many states does ownership require? | [Arbitration models](https://github.com/freecomputation/arbiter-synthesis/tree/d5cb81881335ea91dc37a2e24f545a404a9ac0d7/docs) |
| 14–29 | How long can a spent permission affect a future choice? | [Ring counts and witnesses](https://github.com/freecomputation/arbiter-synthesis/tree/d5cb81881335ea91dc37a2e24f545a404a9ac0d7/research) and [Lean proofs](https://github.com/freecomputation/arbiter-synthesis/tree/d5cb81881335ea91dc37a2e24f545a404a9ac0d7/proofs) |
| 30–32 | How can a finite specification generate a handoff? | [Compiler results](https://github.com/freecomputation/arbiter-synthesis/blob/d5cb81881335ea91dc37a2e24f545a404a9ac0d7/results/synthesis.md) |
| 33–43 | What has to survive the replacement of a running system? | [CCM](https://github.com/freecomputation/theseus-ccm), [CSM](https://github.com/freecomputation/theseus-csm), [Theseus](../), [endpoint](../minimal-tcp/) and [equivalence](../equivalence/) |
| 44–48 | Which request bits are missing from disk and when can their space be reused? | [Experiments 28](../residual.md), [29](../live.md), [30](../packed.md) and [31](../ring.md) |
| 49–53 | When can discrete measurements approach a continuum of rates? What limits the claims? | [Rate checks](../exchange/rates.py), reproduction instructions and references |

## Supplement · Experiments 32 through 35

**[How much does a fault-tolerant handoff cost?](handoffs.pdf)** · 6 pages · [Direct PDF](https://freecomputation.org/papers/handoffs.pdf) · [SHA-256](handoffs.pdf.sha256)

The original 53-page edition ends at Experiment 31. The supplement adds the
[minimum for single correction](../shield.md) and the [effect of a trusted schedule](../phase.md).
Page 1 gives the two information contracts, page 2 derives the exact frame widths
and page 3 compares the QEMU results and two incorrect continuations.
Page 4 shows how the receiver can [correct a wrong assumption](../side.md).
Page 5 proves when local observations can distinguish two continuations
under separate error limits. Page 6 shows [two histories with the same
six bytes](../split.md#a-wrong-continuation-in-six-bytes) and gives the new QEMU results.

The run counts are read from the [53-boot archive](../shield-results.txt),
[83-boot archive](../phase-results.txt), [104-boot archive](../side-results.txt)
and [144-boot archive](../split-results.txt).
Each larger suite includes its predecessors. The [first edition of the supplement](https://github.com/freecomputation/theseus/blob/91624dca23e82e12b9abfe210b843d8dd4276a4b/paper/handoffs.pdf)
ends with Experiment 33. The [second edition](https://github.com/freecomputation/theseus/blob/23ef7be2d4bf6bdfb01230abc4857a2a9f26b411/paper/handoffs.pdf)
ends with Experiment 34.

For a short reproducibility check without a guest or external packages, run
`python3 paper/replay.py` from the repository root. The [standalone replay](replay.py)
reconstructs the two histories on page 6, checks the first difference
and verifies the recorded disk digests. Pass `--trace` to print the
modeled wrong continuation. The [live test](../split.md) also checks the
running kernels and guest memory.

To rebuild the supplement from the repository root, use Python 3.10 or newer and
ReportLab (published version 4.4.10). Run `python3 paper/handoffs.py`.
The [source](handoffs.py) checks counts, active widths, position coverage and
matched disk digests while building the tables. Both papers are research preprints.

## Scope and verification

Section 15 names the exact source versions. The systems record extends through
[Theseus b500d97](https://github.com/freecomputation/theseus/tree/b500d973c4ea8d913245ba61effc57635f51029c).
The paper draws earlier results from the recorded experiments and separates mathematical proofs,
finite checks, machine-checked lemmas and live traces. It has not undergone external peer review.

The [38-boot suite](https://github.com/freecomputation/theseus/actions/runs/53198935906)
includes the earlier exchange tests and the new circular buffer. Compare its
[results](../ring-results.txt) with the [protocol and failure control](../ring.md).
The four bytes count only the residual payload for one pending transfer.
The successor also needs the earlier checkpoint, command and completed sector.
These are QEMU tests. Physical hardware validation remains open.

## Building the paper

Use Python 3 with ReportLab, a shell, sha256sum and pdfLaTeX with Latin Modern,
AMS, booktabs, geometry, microtype, fancyhdr, titlesec, enumitem, xurl, hyperref
and bookmark. The published build used pdfTeX 1.40.26 and ReportLab 4.4.10.

From the repository root, verify the downloaded PDF first, then rebuild the document.

```sh
cd paper
sha256sum -c continuity.pdf.sha256
sh build.sh
```

[continuity.tex](continuity.tex) sets the reading order.
[figures.py](figures.py) rebuilds both illustrations, including the three series of 100 measured widths
from [widths.csv](../exchange/widths.csv). The script runs three typesetting passes and checks
for unresolved references and overfull boxes. The checksum identifies this edition.
Different TeX distributions, fonts and package versions can change the binary output.
The paper build does not run the kernels. For that, follow [Experiment 31](../ring.md)
and use the repository's disposable scratch disks.
