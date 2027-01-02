# What must a successor remember for the next successor?

Free Computation · Experiments 44–45 · 1 January 2027

[Mathematical results](theory.md) · [Bounded delegation proof](relay-bound.md) · [Trial record](results.txt) · [Interactive article](https://freecomputation.org/delegation.html)

[Experiment 46](horizon.md) gives each receiver the stage number.
It proves a sharp three-handoff threshold for signed indices and
quantifies the extra cost of extending a previously fixed plan.
[Tests and reproduction](horizon-tests.md)

A controller can answer every question it will ever receive and still
be unable to tell its replacement what to do. The compiler below takes a
finite protocol, several possible receivers and a statement of what each
already knows. The outgoing owner sends a label before learning who will
take over. We solve both the one-time and repeatable versions exactly
for small explicit machines.

**A sharp separation.** In one family a single handoff always needs
one bit. Repeated handoffs require enough labels to distinguish all
$2d$ states in the worst case. This gap grows without bound as d grows.
Even the graph of all pairwise conflicts propagated backwards through
every command word stays two-colorable. See [Theorem 3](theory.md).
In a second family, each extra permitted shift before a later handoff
costs exactly one more bit until the entire logical state is necessary.
These statements concern the message alone under the stated context
assumptions. They do not count the external source of context.

## Two compiler modes and their exact counts

| Model | States | Single labels | Repeatable labels | Single bits | Repeatable bits |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Five-position pointer](ring.json) | 5 | 3 | 3 | 2 | 2 |
| [Shift register](shift.json) | 16 | 4 | 16 | 2 | 4 |
| [Four-state path](path4.json) | 4 | 2 | 3 | 1 | 2 |
| [Five-state path](path5.json) | 5 | 3 | 4 | 2 | 2 |
| [Three signed indices](signed.json) | 6 | 2 | 6 | 1 | 3 |

Each state contains all facts that can affect the specified observations.
The shift example has a front bit, a parity query about previous commands,
and a permission decision. It does not model a full event journal or
give physical exclusion to a copy of the decision. Adding another
observer or changing its side information can alter every count.
The previous [finite handoff compiler](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/synthesis.md)
handles a fixed observation with a common context.

## Reproduce without VMs

Run from the Theseus root using Python 3.11 or newer, without -O.

```sh
sh continuity/check.sh
cd continuity
python3 compile44.py ring.json > /tmp/ring.cert.json
python3 check.py ring.json /tmp/ring.cert.json
python3 compile44.py ring.json --refute examples/bad.json
python3 chain.py ring.json /tmp/ring.cert.json
python3 emit.py /tmp/contract-tables ring.json shift.json path4.json path5.json signed.json
```

The JSON object has a zero-based start state, command and channel names,
a rectangular steps table, and receivers. Each steps[state][command]
contains a successor and a vector of integer replies. Each receiver
specifies a name, a mask of zero-based reply indices, and an integer
side label for each state. Unreachable rows are checked but excluded
from optimization. Every command must have an explicit transition.
The [model builders](models.py) describe the five inputs.

* [compile44.py](compile44.py) refines projected behaviors, constructs
  conflicts and finds a minimum coloring by exact search. Each edge
  records the first conflicting receiver in input order and its
  lexicographically first shortest distinguishing command sequence.
  A candidate array has one label per raw state and −1 at unreachable
  states. Refutation returns two access histories, the common label
  and context, a future command sequence and its unequal replies.
  A null result means no one-time collision. It says nothing about
  repeated use.
* [check.py](check.py) checks the one-time certificate by a separate
  traversal of raw state pairs and an independent search for a smaller
  alphabet. The tools share model validation. [Examples](examples/)
  include certificates, repeatable covers and a failed assignment.
* [chain.py](chain.py) searches for the least family of possibly
  overlapping state sets closed under later transfers. It does not
  assume that a receiver was given the true source state.
* [emit.py](emit.py) generates Rust and C arrays and a reply dictionary.
  Each model produces two profiles in order. A local row tracks the
  set of states consistent with the evidence. The emitter checks
  unanimous replies and rejects a repeated transfer without a label
  covering the entire set. Sender rows execute prefixes silently.
  The sample ABI supports byte-sized labels, commands, receiver and
  context IDs, and fewer than 65,535 16-bit table entries. The generic
  optimizer has exponential worst-case costs. It targets small models.

## QEMU

The [workflow](../.github/workflows/contracts.yml) uses the existing
[relay build](../relay/build.sh) on Ubuntu 24.04. Install Rust via rustup,
GCC with static libc, cpio, qemu-system-x86 and an updated apt index.
The script unpacks the Ubuntu kernel package in a disposable directory.

```sh
rustup target add i686-unknown-linux-gnu
tmp=$(mktemp -d)
sh continuity/build.sh "$tmp/guests"
python3 -u continuity/live.py "$tmp/guests"
```

The [recorded run](https://github.com/freecomputation/theseus/actions/runs/53218823279)
booted the [Theseus guest](guest.rs) and [Linux PID 1](init.c) with the
same generated tables and separate interpreters under QEMU 8.2.2 TCG.
This is a new kernel test profile, not a change to the downloadable ISO.
No host disks or network were attached. Each profile switches both ways.
The [driver](live.py) builds every reachable source state by commands,
requests the label, supplies a receiver and its allowed context, and
compares the projected reply against the original machine. Test
instrumentation tracks the true state to supply context and check
results. It never sends the reference state as an extra recovery field.

Across ten profiles the driver counted **7,368 installations** and
**9,928 checked receiver commands**. Of the installations, 2,248
exercise every state, receiver, first command and starting direction
in both modes. The other 5,120 are ten chains of 512 alternating
installations, with zero to three commands between cuts. The 1,184
counted refusals include 60 invalid installation tests and 1,124
attempts to delegate a one-time profile. Additional checks reject a
second export after state release and a command after failed installation.
Release clears logical ownership. It is not a physical memory scrub.

Two separate collision controls, one per direction, use the 000 and
010 register example from the [proof](relay-bound.md). After a common
push, the final reader sees the same side bits. The four possible
second labels give replies 0,1,0,1 respectively. No single choice
satisfies both histories. The repeated profile returns the correct
0 and 1. The universal lower bound is mathematical, independent of
this measurement.

The serial wire uses hexadecimal commands. Opcode 0 selects a profile,
1 steps a command, 2 exports a label and drops the current row, and 3
installs a profile, receiver, side value and label. Each argument is an
octet. The bit counts in the table are logical minima, not physical
serial lengths. PROFILE rows report model, mode, label count,
installations, checked receiver commands, counted refusals and SHA-256
of the concatenated installation triples and command quadruples from
the driver. The workflow compares every row and collision control.

## Independent checks and scope

[test44.py](test44.py) covers all 1,099 labeled simple graphs on one
through five vertices, all 65,536 two-state two-command machines with
three binary replies under each of eight masks, delayed observations,
unreachable states and certificate mutations. All 32 one-bit
assignments to the five-position example are refuted in [test45.py](test45.py).

For repeated handoffs, test45.py enumerates complete candidate families
independently for 5,832 three-state contracts and the smaller published
models. It compares counts with the solver, checks the parameterized
families, and exhausts the reachable pairs of reference state and
generated row with every legal next command and transfer for all ten
profiles. The 16-state shift minimum also has a direct clique proof.
These are written proofs, finite exhaustive checks and live examples.
They do not constitute machine verification of the compiler, toolchains
or hardware, nor a claim of historical priority.
