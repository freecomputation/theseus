# What has to survive a kernel replacement?

**Free Computation · Research record · 1 January 2027 · Experiments 23–27**

A calculation can finish with the correct answer even though the machine
has lost continuity. In two deliberately altered transfers the arithmetic
task reached **500,500**. Each run disagreed with the reference on all
100 reports after the first change of kernel. Each left a different disk.

We therefore compare the observations that a successor owes, including
future replies and device effects. This record links three different
contracts. The measurements below should be read within each contract.

## 23. A live TCP endpoint

[Contract, proof and reproduction](../minimal-tcp/) ·
[Five-capture replay](../minimal-tcp/results/check.log) ·
[Packet evidence](../minimal-tcp/results/live/observer.json) ·
[Partial output](../minimal-tcp/results/payload/) ·
[Two-guest validation](https://github.com/freecomputation/theseus/actions/runs/53109937752)

Given the application receipt and other specified context, a successor
can regenerate a 69-byte outstanding report. It still needs a destination
port, the peer sequence information and a queued 32-digit hexadecimal
request. Those fields occupy 16, 32 and 128 bits. The domain in the
proof makes **176 bits** necessary and sufficient for this part of the
continuation. The complete control record, including other state, fell
from 460 to 338 bytes. No lower bound of 338 bytes is claimed.

Both reduced formats reconstructed all 500 archived records byte for
byte. Two archived live runs used the 338-byte record. Each switched
100 times while a Linux peer saw 101 ordered reports on one connection.
The partial-output run retained a 16,386-byte prefix across every stop.
Both produced all 131,118 expected bytes. The existing capstone harness
uses a temporary integration of the Rust codec. No change to the stock
capstone format or downloadable ISO is implied.

## 24. A precise observation rule

[Model and assumptions](../equivalence/) ·
[Simulation](../equivalence/Simulation.lean) ·
[Capacity](../equivalence/Private.lean) ·
[Machine checks](../equivalence/run.txt) ·
[Main validation](https://github.com/freecomputation/theseus/actions/runs/53110022184)

In the two-task model, remove the administrative replacement events
and the rejections that had no visible effects. The uninterrupted
execution on the remaining requests has the same logical reports and
disk states. The induction allows either task order because the tasks
update disjoint state. It permits a full copy or reconstruction from
the generation and a private message. It proves a safety property for
finite traces. It does not guarantee progress or prove a compiled kernel.

The receiver first reports generation, a 32-bit stream word and an
eight-way position. It has no other evidence of past requests before
making this report. At generation `g`, the position is `(g+k) mod 8`,
where `k` counts the two-sector requests. This gives `min(g+1,8)`
positions. Every stream word can be forced by the last input,
independently of the chosen position. Summing over cuts 1 through 100
gives 779 generation-position pairs and **779 × 2³²** distinct reports.
Thus 41 fixed bits cannot suffice. Seven generation bits, 32 stream
bits and three position bits attain **42**. A known generation from
7 through 100 leaves **35**. Outside information can change that count.

## 25. Derive the distinctions

[Finite protocols and proof](https://github.com/freecomputation/arbiter-synthesis/blob/main/docs/synthesis.md) ·
[Five experiments](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/synthesis.md) ·
[Rust checker](https://github.com/freecomputation/arbiter-synthesis/blob/main/src/bin/handoff/verify.rs)

For each reachable state of a deterministic finite command/reply table,
the compiler groups states that produce identical replies on every
future command sequence. The checker verifies the classes and a shortest
distinguishing input for each different pair. On one arbitration graph,
changing only which replies the observer sees changes the minimum from
101 codes (seven bits) to 138 (eight).

## 26. Generate executable code

[Compiler](https://github.com/freecomputation/arbiter-synthesis/blob/main/src/bin/handoff.rs) ·
[Disk table](https://github.com/freecomputation/arbiter-synthesis/blob/main/synthesis/rotor.mealy) ·
[Certificate](https://github.com/freecomputation/arbiter-synthesis/blob/main/synthesis/generated/rotor.txt) ·
[Generated Rust](rotor.rs) ·
[Main validation](https://github.com/freecomputation/arbiter-synthesis/actions/runs/53109802373)

Across five contracts, the checks covered 12,743 reachable transitions
and 48,994 distinct class pairs. The disk controller's 16 raw states
collapse to eight positions. A successor reconstructs a representative
without retaining the last command bit. This use of finite-machine
minimization depends on a complete input specification. The tool does
not infer which observations matter from arbitrary source code.

## 27. Run the result in both kernels

[Experiment and limits](README.md) · [Guest](kernel.rs) ·
[Independent peer](verify.go) · [Logical trace](results.csv) ·
[Run summaries](results.txt) ·
[Rebuild](https://github.com/freecomputation/theseus/actions/runs/53109983381)

The guest uses the generated three-bit position codec and the shared
two-task model. Two separately linked Rust builds replace the active
coordinator, cooperative scheduler, page allocator, page tables, IDE
driver and serial routines in one running VM. Four valid runs, two in
each direction of initial ownership, each crossed 100 boundaries.
Every report and every checked disk image agreed with both steady runs.
A 48-byte full frame and a 16-byte compact frame gave the same results.
The 42 bits refer to the semantic payload of the latter under the stated
assumptions. Neither the complete kernel nor the disk fits in 42 bits.

## How to reproduce the series

From the Theseus root run `make check-minimal-tcp` for the stored captures,
`make check-equivalence` with Lean 4.8.0, and `make check-exchange` with
the Rust i686 target, Go, GNU binutils and QEMU. For fresh TCP guests
use the [live instructions](../minimal-tcp/#reproduce). Run the
[compiler checks](https://github.com/freecomputation/arbiter-synthesis/blob/main/results/synthesis.md)
from the separate arbiter-synthesis checkout. The repository workflows
record the exact commands, tools, checks and expected failures.

The TCP guest and the two-task IDE guest are separate experiments.
No single run combines every demonstration. The boundary assumptions
exclude unsynchronized mid-operation replacement and arbitrary host
kernels. These records establish the results for the stated models and
fixtures. They establish no claim of historical priority.
