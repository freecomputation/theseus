# Experiment 30 · Can a discrete residual have a continuum of rates?

**Yes, as a limit.** Individual fields use whole bits. For the generalized
addition model, every real number in [0,1] is the limiting fraction of
bits that must be retained along some consistent sequence of increasingly
wide observations. The domain allowed to grow matters. Holding a small
generation count fixed gives a very different answer.

[Live measurements](packed.md) · [Finite checks](exchange/rates.py) ·
[Output](exchange/rates.txt)

## What is being minimized?

Fix a word width n ≥ 1, a known addend d and a reachable observation

    y = x XOR ((x + d) mod 2ⁿ).

The receiver needs x exactly. A known rotation of a previous stream
XORed with the sum is also a one-to-one function of x. As in
[Experiment 28](residual.md), assume no other information about x,
and require the same field length for every x compatible with this
observation. In particular, a message length cannot secretly convey x.

Let w count the ones in the low n−1 bits of y. Exactly 2^(n−w) inputs
are compatible. To see this, write c for the carry entering bit i.
Then y[i] = d[i] XOR c. Where y[i] is zero the outgoing carry equals c
regardless of x[i]. Where y[i] is one, the outgoing carry equals x[i],
so the next observed bit fixes x[i] unless this is the top bit.
The top bit is always free. Reachability ensures all required carries
are consistent. Varying any free choice preserves the later carries.

Thus the exact conditional width is **k = n − w**. The encoder writes
those k free choices and the decoder supplies the rest. Every integer
width 1 through n occurs. For k = n choose d = 0. Otherwise take d = 1
and x = 2^(n−k−1) − 1, which makes exactly n−k low bits change.

For a list of independent observations with all compatible combinations
allowed, counts multiply. A fixed-width joint code needs the sum of
the k values. Packing attains this sum. For the live machine we use
only the per-cut argument. Each request can vary with the earlier
history held fixed and a report is due before the next request. The
sum measures bits appended online. No offline minimum for compressing
an entire dependent execution, or minimum peak RAM, follows from this.

## A continuum from consistent prefixes

Choose any real α in [0,1]. Define F(m) = floor(αm) for m ≥ 0.
Construct an infinite sequence of low-to-high bits by setting

    d[i] = 1 − (F(i+1) − F(i)),    x[i] = 0.

Each difference is zero or one. At width n use the first n bits
of both sequences. Extending the word never changes earlier bits.
With x = 0 the observation is d, so summing the low n−1 bits gives

    k(n) = 1 + F(n−1).
    |k(n)/n − α| ≤ 1/n.

Every limiting fraction is therefore attainable, and no limit can be
outside [0,1]. The bound still tends to zero if the field is stored
in whole bytes, since rounding adds at most seven bits. For example
α = 1/√2 gives 22 of 32 bits and 2,896 of 4,096 bits. These are
mathematical examples with variable addends, not larger QEMU words.

**Restriction.** Fix an ordinary nonnegative integer d and a single
consistent input bit sequence instead. Above the highest bit of d,
the carry can persist through ones, but once it stops it cannot
restart. Consequently y is eventually all zeros or all ones. The
limiting fraction is then 1 or 0. The interior of the interval in
the construction depends on permitting d to grow with n. An arbitrary
infinite bit sequence also need not have a finite algorithm generating
it. No finite machine realizes an uncountable set of states.

## Another limit at fixed word width

For a succession of independent 32-bit trials use the 32-bit case
(d = 0) whenever F(j) − F(j−1) is one, otherwise the one-bit case
(d = 1, x = 0x7fffffff). These are witnesses for observations.
The decoder still must work for every compatible input. The first
N trials require N + 31 F(N) bits under that contract. Their mean
approaches 1 + 31α bits per trial. One final byte rounding adds at
most 7/N bits per trial. This construction chooses independent
addends. The live experiment increments d and stops at 100 handoffs.

A narrower statement applies to the measured traces themselves.
Concatenate independent repetitions of the stress and reference runs,
carrying the bit offset across runs in the mathematical model. If the
fraction of reference runs tends to α, the average payload per handoff
tends to 16.39 + 11.10α bits. This is a consequence of the recorded
lengths. The QEMU runner starts a fresh buffer for every boot.

## Verification scope

Run `python3 exchange/rates.py` from the repository root. The check
enumerates 349,524 pairs at widths 1–9, counts the compatible inputs,
checks all possible widths at each n, and checks four prefix constructions
and trial mixtures through 4,096 steps using integer arithmetic. Finite
checks illustrate the argument. The limit follows from the floor bounds.
