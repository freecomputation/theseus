# Experiment 46 · The cost of an extra handoff

Free Computation · 1 January 2027 · [Theorems](horizon.md) · [Interactive example](https://freecomputation.org/horizon.html) · [Record](results46.txt)

## Protocol and implementation

A state is numbered 2i+b for index i and bit b. A reader receives
the true index and must return the current bit on each command.
A blind service receives no state-dependent context and must return
zero. Every command updates the state even when the owner is blind.
The handoff number and public schedule choose the installed profile.
The sender exports its label before knowing the next service.
The next receiver gets only the profile, service, declared side
reading and label. The harness knows the reference state and supplies
the index only to a reader. See the [exact assumptions](horizon.md).

The [generator](horizon.py) emits a schedule with one list of blocks
per handoff. For instance, [one](examples/horizon-3-1.json),
[two](examples/horizon-3-2.json) and [three](examples/horizon-3-3.json)
handoffs on three indices require peak counts 2, 4 and 6. The
[extension](examples/extend-3-2.json) preserves the first two mappings
and adds eight final labels. The extension changes the ability to
export at a formerly terminal stage. An already halted service need
not have retained sufficient information.

[emit46.py](emit46.py) uses the [finite compiler](emit.py) with
different incoming and outgoing families. At installation the local
row holds the set of possibilities compatible with the fresh context.
Commands update the whole set. The outgoing label names a block
containing the current set, with ties broken by the first match.
Terminal rows refuse export. A raw start uses the first incoming
family to encode a state reached by a command prefix. The Rust
[Theseus kernel](guest.rs) and [Linux C PID 1](init.c) interpret
the same generated tables. The tests use the serial profile of
Experiment 45 on two separate single-vCPU QEMU guests. Neither
has a network interface or host block device. These are logical
widths. The serial protocol transmits byte fields in hexadecimal.

## Exact scope of the small generator

The generator handles one and three-or-more handoffs by the general
constructions. For two it explicitly supports 2 through 14 indices.
These are the certified peak label counts.

| Indices | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Peak labels | 4 | 4 | 5 | 6 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 |

The [proof](horizon.md) covers the small cases directly. For seven
through fourteen, d first labels of size two suffice. Take d columns
with distinct three-element supports containing row zero among d rows.
Any two have a common one, a common zero and both off-diagonal patterns.
For the lower bound, try one fewer label. At least one first label
contains three states. The second table must have strength at least
three. Fix the less frequent value in one column. The remaining
columns on the selected rows must have strength two. At most six
rows remain. The generator checks this smaller problem exactly by
complementing each column to start with a zero and enumerating
mutually compatible binary columns. On four, five and six rows
the maxima are three, four and ten columns. The required number
exceeds the applicable maximum, or fewer than eight labels cannot
supply the eight patterns on three columns in the first place.
Only the three specified extension schedules have a live generator.
The general theorems do not depend on those implementation limits.

## What the tests check

[The live driver](live46.py) boots one instance of each guest and
reuses them for every case. The two starting orders are always tested.
A case is a sequence starting from a reset and an access word, followed
by the specified installations and commands. Counts exclude raw setup
commands, repeated-export checks and the separate failure controls.

* For one handoff each initial state and receiver is tested.
* For two, a breadth-first search obtains a shortest command word
  reaching each different set from each first block under a blind
  receiver. Every member of the original block runs that word, followed
  by both possible final receivers. Separate cases use the reader first
  and exercise each of the three possible single commands.
* For three, the test takes all six states, all eight receiver sequences
  and both intervening words independently chosen from the empty word
  or one of the three commands. The final command sequence in each
  case is rotate, swap, flip, rotate.
* The LIMIT control pools the actual first-stage images behind each
  second label. For three indices the four final rows are 000, 011,
  101 and 110. A blind owner of row 000 can reach every one of the eight
  rows. Reusing the four labels for another reader misses 001, 010,
  100 and 111. The old terminal profile correctly refuses export.
* The LATE schedules preserve earlier labels, give the old terminal
  receiver an export operation and exercise every signed image of
  block zero. Each extension tests every possible true index for each
  image in both starting orders. The final reader has to report the
  right bit. An eight-label extension has eight actual outputs, not
  just eight slots in a table.

[test46.py](test46.py) enumerates smaller candidate families directly
from the transition table. It checks feasibility by exploring whole
sets of possible states. It independently minimizes the peak label
count at two through four indices for each horizon from one through
six, with no use of the covering-array or symmetry arguments.
[audit46.py](audit46.py) uses the live schedule and the declared
covers to recompute the expected digests, using the model transitions
instead of the drivers' step function. Separately it explores the
reachable product of the model state, generated row, receiver and
stage with all legal commands and handoffs. This includes arbitrary
finite command words for the nine tested schedules. It is a check
of the generated logical tables, not a formal proof of the binaries
or physical device behavior.

## Results and reproduction

[All nine schedules passed](https://github.com/freecomputation/theseus/actions/runs/53221152541)
on QEMU 8.2.2 TCG with Theseus and Linux 6.8.0-163-generic. There
were 19 generated profiles. [The record](results46.txt) gives one
suite, excluding the earlier pilot and subsequent replays.

| Indices | Labels by stage in this implementation | Cases | Installations | Checked commands |
| ---: | --- | ---: | ---: | ---: |
| 3 | 2 | 24 | 24 | 96 |
| 3 | 3, 4 | 360 | 720 | 2,192 |
| 3 | 6, 6, 6 | 1,536 | 4,608 | 8,448 |
| 4 | 4, 5 | 864 | 1,728 | 6,272 |
| 5 | 5, 6 | 1,720 | 3,440 | 14,384 |
| 6 | 6, 6 | 3,024 | 6,048 | 29,840 |
| 3 | 3, 4 then 8 | 96 | 288 | 744 |
| 3 | 2 then 8 | 48 | 96 | 324 |
| 4 | 2 then 16 | 128 | 256 | 1,040 |
| **Total** | | **7,800** | **17,208** | **63,340** |

E46 gives the planned handoff count. LATE counts the old handoffs
before adding one. Each digest covers the starting order, stage,
state, label, receiver, context and word length followed by each
command and its actual response symbol. PRODUCT lines give indices,
planned or original horizon, reachable configurations and checked
transitions, in the same schedule order. The independent checker
matched all 18 exact minima, checked 36 plans and rejected eight
invalid certificates.

Run from the repository root with Python 3.11 or later and assertions
enabled. The first three commands are offline. For the VM commands
use the [Experiment 45 build environment](README.md#qemu). The
[workflow](../.github/workflows/horizon.yml) checks both the recorded
and newly measured profiles, and compares the example schedules.

```sh
python3 continuity/horizon.py 3 2 --extend
python3 continuity/test46.py
python3 continuity/audit46.py
rustup target add i686-unknown-linux-gnu
tmp=$(mktemp -d)
sh continuity/build.sh "$tmp/guests" horizon
python3 -u continuity/live46.py "$tmp/guests" > "$tmp/live"
python3 continuity/audit46.py "$tmp/live"
```

These trials test messages under declared side information in a
finite machine. They do not measure elapsed time, charge for each
byte in the harness, test arbitrary operating system migration or
demonstrate exclusive control of physical effects.
