# Experiment 48 · What must survive replacement?

Free Computation · Theseus · 1 January 2027

[Interactive article](https://freecomputation.org/future.html) · [Proof](proof.md) · [QEMU test record](testing.md) · [Automated run](https://github.com/freecomputation/theseus/actions/runs/53231946145)

**The successor must be able to distinguish every pair of pasts that some allowed future can tell apart.** A class of pasts with identical future replies can share one message. With a fixed deterministic service, no side information and zero errors, count the classes and round the base-two logarithm up. The resulting fixed width is necessary and sufficient. It can be zero.

This is the classical state-equivalence criterion used in [Experiment 44](../continuity/theory.md). Experiment 48 works out six exact minima for the same running Theseus task. We change only what the client is entitled to observe. Unlike [Experiment 47](../quantum/), there is no average over questions and no acceptable error.

## One workload, six contracts

After a request, the service has a 32-bit rolling stream, a cursor on eight positions and an arithmetic task driven by the generation. It halts on request 101. Replacement can occur after any of requests 1 through 100. The client sees each subsequent reply including halt. A single profile remains fixed during a run.

| Profile | Additional data returned after each request | Bits if cut 7 is known | Bits if cut 100 is known | Bits if cut number is unavailable |
|---|---|---:|---:|---:|
| Full | Complete task report and cursor | 35 | 35 | **42** |
| Match | Is the stream equal to one shifted left by the cursor? | 35 | 35 | **42** |
| Low | Bit zero of the stream | 32 | 1 | **39** |
| Fold | XOR of stream bits 0 and 16 | 16 | 1 | **23** |
| Parity | XOR of all stream bits | 1 | 1 | **8** |
| Stop | No data beyond the halt flag | 0 | 0 | **7** |

With no cut number, **3,345,779,523,584** different future behaviors are possible for Full. The same holds for Match. Each stream and cursor pair has a unique pattern of which next requests can return yes. One reply reveals just one data bit. Preparing for every possible next request can still require remembering the entire pair. The [derivation](proof.md) also explains why the count changes when the cut number is available.

**Where one bit stops mattering.** Compare stream values 0 and 1 at cut 69 under Low. The first 31 replies agree on any shared continuation. The 32nd reply differs on the halt request. Start the same comparison at cut 70 and the task halts one step too soon for the difference to appear. The two histories now share a code. Both cases were exercised across both kernels in both directions.

## What ran

* [Theseus in Rust](guest.rs) and [Linux PID 1 in C](init.c) exchanged ranks in QEMU. For each view and workload there were two uninterrupted controls and two alternating runs. The 36 alternating runs completed 3,600 handoffs. All 72 runs matched the application reference.
* In [12 separate transfers](cold.txt) the sending VM exited before the receiving VM booted. Each new guest refused work before installation and completed its run with the correct replies.
* [The checks](results48.txt) exercised every cut, invalid ranks, rare Match inputs and deliberately shortened encodings. The [finite models](rank.txt) check reduced state spaces exhaustively. The general guarantee comes from the proof.
* Download the [paired-guest trace](trace.tsv.gz) and the [fresh-boot trace](cold.tsv.gz), or verify both from a checkout with Python 3.10 or later.

```sh
python3 -B future/check.py
```

The [test guide](testing.md) includes QEMU reproduction, assumptions, signal definitions and machine-readable formats. The VMs use the unknown-cut format. The serial test frame carries a rank in a padded 64-bit field. The table gives minimum logical payloads, excluding protocol framing, static programs and host instrumentation.

**Scope.** These are exact results for the specified application replies. No old RAM image is given to the new guest. A host coordinates replacement and keeps a verification record. Disk contents, external side effects, uninterrupted timing, operating system identity, crash recovery before export and ownership enforcement are outside this experiment. A different observable interface can require a different answer.
