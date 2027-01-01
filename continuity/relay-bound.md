# Experiment 45. What does the right to delegate cost?

Free Computation · 1 January 2027

A receiver can know enough to answer every question it will ever be
asked and still know too little to hand the computation to someone
else. We give a family in which the minimum handoff grows by one bit
per permitted shift, up to the size of the entire logical state.

## Machine and observations

Fix an integer $m\ge 1$. The machine starts at $(p,h)=(0,0)$, where
$p$ is an $m$-bit register and $h$ is a bit. Number register positions
from zero at the least significant end. Write $b=p_{m-1}$ for the
head bit. Each command produces three binary replies **before** the
state update.

| Command | F | H | A | Next state |
| --- | --- | --- | --- | --- |
| `PUSH0` or `PUSH1`, with input bit $x$ | 0 | 0 | 0 | $((2p+x)\bmod 2^m,1-h)$ |
| `MARK` | 0 | 0 | 0 | $(p,1-h)$ |
| `PEEK` | $b$ | $h$ | 0 | $(p,h)$ |
| `TRY0` or `TRY1`, with claimant $i$ | 0 | 0 | 1 exactly when $h=1$ and $i=b$ | $(p,h)$ |

Every state is reachable. Push the bits of $p$ from most significant
to least significant, then use one `MARK` if needed. H observes a
single fact about the past, the parity of pushes and marks. A predicts
a grant decision. The machine has no device that enforces exclusive
ownership.

At the first boundary a sender knows the full state and sends a
fixed-width message **before** learning which receiver will take
over. Each receiver answers only its own column for every subsequent
command sequence. F and A are each given the current low $m-1$ bits
of $p$ upon taking over. For $m=1$ this is the empty string. H gets
no side information. All commands are possible in every state.

The side information is a fresh, exact reading from an external
oracle at that handoff. It is charged separately from the message
width. The oracle gives H no information, and it supplies no updates
during ordinary execution. No past transcript, feedback, timing
signal, detached copy of the sender or other channel is available.
All protocols are deterministic and must be correct without error.

## One handoff

**Proposition.** Without delegation the exact minimum is four
messages, or two bits, for every $m$.

**Proof.** Send $(b,h)$. H tracks $h$ using the command sequence.
F and A combine $b$ with their side information to recover $p$.
They can then run the transition table. For necessity, fix all the
low $m-1$ bits and vary $(b,h)$. If two of these four states differ
in $h$, H distinguishes them with `PEEK`. Otherwise F receives
identical side information but must give different replies to
`PEEK`. All four first messages must differ. ∎

## A receiver that can delegate

Now permit an initial H receiver to pass the computation to any
final receiver after a command word containing at most $t$ pushes,
where $t\ge 0$ is an integer. The word may be empty. The relay can
use its incoming message and the intervening commands. A new F or A
gets the low bits **at the new boundary**. The final receiver must
answer its column for arbitrarily long continuations, with no further
limit on pushes. The budget concerns only the interval before
delegation. Both handoffs use a common width.

**Theorem.** Put $d=\min(m,t+1)$. The exact minimum common width is

$$
B(m,t)=1+d=1+\min(m,t+1).
$$

In fact, the first message alone requires at least $2^{1+d}$
distinct values, even if the relay can send an arbitrarily long
second message and knows the final receiver's identity.

**Lower bound.** Fix the low $m-d$ bits of $p$. Let the other $d$
bits and $h$ vary freely. We show that these $2^{1+d}$ reachable
states are pairwise incompatible with any shared first message.

If the two $h$ values differ, select H and issue `PEEK` before
delegation. Otherwise the registers differ. Let $r$ be the **least**
significant position where they differ. Since $r\ge m-d$, the number
of shifts

$$
k=m-1-r
$$

lies between zero and $d-1\le t$. Give H the same $k$ copies of
`PUSH0` in both executions. Every difference above $r$ has shifted
out. The difference at $r$ is now the head. Everything below it
agrees, including the newly inserted zeros.

If the first messages coincided, H would have the same information
in both executions and would produce the same second message. Choose
F as the successor. Its fresh low bits also agree. Yet `PEEK` must
return two different head bits. This contradiction works separately
for every pair, giving a clique of the claimed size. ∎

**Upper bound.** Send $h$ and the highest $d$ bits of $p$. An initial
F or A can recover the full register. An initial H tracks $h$ exactly.
It can simulate $p$ after initially filling the omitted low bits with
zeros. After $k<m$ pushes, the true head is the old bit at position
$m-1-k$. If $k\le t$, that bit was sent. After $k\ge m$ pushes, the
entire register consists of observed input bits. Marks, peeks and
tries never move the register. Thus H knows the true head whenever
it may delegate. Send the current head and parity, padding to the
common width. The one-handoff construction completes the proof. ∎

The lower bound needs only F and H. Including A adds no cost in this
family because F's head and H's parity together determine the grant
reply. That dependence is a property of the specified table.

### A two-bit code that fails after one push

Take $m=3$ and the states $(000,0)$ and $(010,0)$, with the registers
written in binary. The optimal one-handoff code $(b,h)$ is `00` in
both. H receives that code, observes `PUSH0` and now knows $h=1$.
The possible registers are `000` and `100`. F gets `00` as its side
information in either case. It must nevertheless return 0 in one
execution and 1 in the other on `PEEK`. A would also disagree on
`TRY0`. The example defeats this particular code. The clique proof
rules out **every** two-bit first code for this budget.

## Repeated replacement

**Cumulative budget.** Suppose any number of H relays may precede the
final receiver, with at most $t$ pushes in total before that receiver.
The same bound is exact. One relay already supplies the lower bound.
For sufficiency, each H sends the current parity and the top $d$ bits
of its simulated register, filling omitted bits with zeros on receipt.
Any error introduced by a truncation lies below the top $d$ positions.
It takes at least $d$ further pushes to reach the head. If $d<m$,
there are at most $t=d-1$ pushes remaining after any truncation. If
$d=m$, nothing is discarded. No relay needs to know the remaining
budget. An intermediate F or A can reconstruct the exact register
from the true head and fresh side bits, so the construction also
permits such intermediate receivers under the same cumulative limit.

**Unbounded delegation.** If H can relay after an arbitrary number
of pushes, choose $t=m-1$ in the lower bound. The exact width is
$m+1$ bits. Sending the entire state suffices for any sequence of
receivers and commands. The same lower bound applies if each H leg
permits even one push and arbitrarily many H legs can be chained
before F. Split the distinguishing pushes across those legs. Equal
incoming messages and identical commands force equal outgoing
messages at every H, since no H receives a fresh side reading.

The clipped formula therefore depends on which paths are permitted
before delegation. A per-leg bound does not impose a cumulative bound.
Unbounded execution after the **last** handoff costs nothing extra
here. Unbounded shifts while retaining the option to delegate can cost
the entire register.

## Interpretation

The proof uses classical distinguishability and the zero-error
conflict-graph argument used in Experiment 44. The quantified object
here is the first message under a specific additional obligation.
It must support decisions by a later observer, even when the relay
itself has no use for the missing bits. These widths count information
at the message interface. They exclude oracle storage, implementation
memory, transport framing, synchronization and authority enforcement.
They do not imply a general formula for all delegated protocols.
