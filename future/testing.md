# Experiment 48 · Reproduction and test record

[Result](README.md) · [Proof](proof.md) · [First run](https://github.com/freecomputation/theseus/actions/runs/53231715019) · [Run with fresh boots](https://github.com/freecomputation/theseus/actions/runs/53231946145) · [CI workflow](../.github/workflows/future.yml)

## What was tested

The first run used revision `0bb1834`. The second used `9f1d1a4`. Both ran on GitHub-hosted Ubuntu 24.04 with QEMU 8.2.2 TCG, Rust 1.100.1, GCC 13.3.0 and Python 3.12.3. Linux reported 6.8.0-163-generic. Each disposable guest had one vCPU, 384 MiB RAM, a serial port and no network, mounted host filesystem or attached data disk. The [VM launcher](../relay/vm.py) is the one used in earlier relay work. No processor or physical memory timing measurements were made.

[build.sh](build.sh) uses the existing [relay build](../relay/build.sh) in a disposable tree. The Rust service starts inside the [Theseus exchange kernel](../exchange/kernel.rs) after memory setup. It uses the original [instruction interpreter and device transition](../equivalence/model.rs), a prefix table for register recovery, and the kernel's live-state area. Linux boots a static C implementation as PID 1. It computes the sums directly and reconstructs registers by iteration. Each guest computes its own label. A successful export invalidates the old logical owner.

The host knows the test case and the expected answers. It forwards the **returned** integer rank and the fixed profile. It does not supply a generation, stream, cursor or earlier requests to the receiver. The serial exchange is deterministic test instrumentation. No claim of covert-channel isolation, physical RAM erasure or concurrent fault tolerance is made. Each new receiver is entitled to answer only its original profile. Upgrading a running Parity service to Full is outside the contract.

## Paired guests

[Driver](live.py) · [Summary](results48.txt) · [TSV record, gzip](trace.tsv.gz)

Both runs produced identical 36,230-row traces. Unless stated otherwise all counts below refer to **one** execution of the suite. The repeated run checks reproducibility.

* **Chains.** Six views × three request schedules × two starting orders × two policies give 72 complete 101-request runs. One policy stays on the original guest. The other switches after every nonterminal request. For every transfer the old guest refused a work request after export. The 36 switching runs therefore exercised 3,600 transfers. The driver compared every reply and exported rank against a host computation that never restored a message.
* **Inputs.** One schedule uses the fixed Python seed 48001. One cycles through boundary words and changes the command bit every three steps. The third solves for inputs that alternate hits and misses of the Match predicate. Mere random sampling rarely exercises a successful comparison.
* **Rank endpoints.** On both guests, install and immediately export the lowest and highest rank at all 100 generations. This gives 2,200 round trips because Stop has one rank per generation. Try the first out-of-range rank, the maximum integer of the chosen width and the maximum 64-bit integer. Also try unknown profiles, an invalid opcode, an invalid command bit, and requests after retirement. The protocol assumes fixed framing and lowercase hex digits.
* **Delayed distinctions.** For streams 0 and 1, build two prefixes that differ only in their last input word, followed by identical requests. Use cut 69 or 70 for Low and 85 or 86 for Fold. Send the actual ranks to the other guest. At the earlier cut the only different reply is the final one, on step 32 or 16. One request later both ranks and all future replies coincide. The latter generalization beyond the tested suffix follows from the rotation proof.
* **Match.** At cuts 7 and 100, use every cursor and 34 streams (zero, all ones, each basis bit), both command bits, the successful word and a one-bit change to the addend. This gives 4,352 checked single steps over two guests.
* **Under-width control.** For each view with minimum width B, the valid ranks zero and 2^(B−1) collide under truncation to B−1 bits. Install the high rank and its truncated value in opposite guests. Repeat with guests reversed. Use all-zero requests until the earlier halt. These are synthetic valid installations. The example rejects this truncation rule. Counting proves the lower bound for every rule.

| View | True cut | Truncated cut | First unequal reply, both directions |
|---|---:|---:|---:|
| Full | 67 | 1 | 1 |
| Match | 67 | 1 | 34 |
| Low | 65 | 1 | 19 |
| Fold | 65 | 1 | 3 |
| Parity | 65 | 1 | 1 |
| Stop | 65 | 1 | 36 |

The [separate replay](audit.py) counts 148 resets, 10,192 installs, 14,088 steps, 5,816 exports and 5,986 expected refusals. These totals include controls and synthetic installations. Only the switching chains contribute to the 3,600 ordinary transfers.

## Source exits before destination boot

[Driver](cold.py) · [Summary](cold.txt) · [TSV record, gzip](cold.tsv.gz)

Each case starts a fresh source VM, runs a prefix, exports, kills the source process and waits for it to exit. Only then does the harness create the destination. The new guest refuses an attempted step, installs the profile and rank, executes the remaining requests and refuses an export after halt. Full uses cut 7, Low 69, Fold 85, Parity 41, Stop and Match 100. Both directions give 12 runs, 24 boots and 1,272 exchanges. The host survives, and export happened cleanly before teardown.

## Replay without a VM

From the repository root with Python 3.10+ and its standard library, run

```sh
python3 -B future/check.py
```

[check.py](check.py) verifies both decompressed hashes. The auditor works from the recorded commands and a second transition implementation. It deliberately uses different representatives for parity and folded pairs. It checks every paired-guest reply and coverage for all guest, profile and generation combinations. The sequence checker verifies that the next owner received the exported label, reconstructs the 72 runs, compares application sequences directly, and matches all 12 fresh-boot sequences with the appropriate uninterrupted runs. It requires a modified reply and a truncated cold record to fail.

[rank_check.py](rank_check.py) computes independent binary row ranks at each generation. It also refines complete future-response tables backward for 2-, 4- and 6-bit stream variants halting at request 12, with eight cursors. The five Full, Low, Fold, Parity and Stop views cover 2,926,560 live state/input transitions across these checks. A separate 8-bit Match calculation at cut 7 tests 1,048,576 transitions and finds 2,048 distinct next-response tables. See the [host results](rank.txt). No exhaustive 32-bit VM enumeration is implied.

## Repeat in QEMU

Use Ubuntu 24.04 with GCC, rustup, Python 3.12 and the distribution package index. The build downloads and unpacks the kernel selected by linux-image-virtual. It does not install that kernel on the host.

```sh
set -eu
rustup target add i686-unknown-linux-gnu
sudo apt-get update
sudo apt-get install -y --no-install-recommends qemu-system-x86 cpio
work=$(mktemp -d)
sh future/build.sh "$work/guests"
python3 -B future/live.py "$work/guests" "$work/trace.tsv"
python3 -B future/audit.py "$work/trace.tsv"
python3 -B future/cold.py "$work/guests" "$work/cold.tsv"
gzip -dc future/trace.tsv.gz | cmp - "$work/trace.tsv"
gzip -dc future/cold.tsv.gz | cmp - "$work/cold.tsv"
```

Kernel versions and image timestamps may change. The comparison covers serial exchanges after boot. CI logs the toolchain and image hashes. Each raw LF-terminated record is guest (T or L), command and reply separated by tabs. Commands have no line ending on the wire. The trace excludes boot banners, which appear in the summaries.

| Command written as hex | Meaning | Successful response |
|---|---|---|
| 0 then profile | Fresh reset | OK |
| 1 then profile then 16 digits | Install a big-endian numeric rank | OK |
| 2 then eight digits then command bit | Execute one request | R followed by fields |
| 3 | Export and retire | K then high and low halves of rank |

Profiles 0–5 are Full, Low, Fold, Parity, Stop and Match in that order. Reply fields are eight lowercase hex digits with a preceding space. Full reports generation, instruction count, PC, halt, four registers, stream and cursor. Stop reports halt alone. The other four give halt followed by the data bit. Invalid operations return INVALID and invalidate the active state. A valid install or reset replaces any prior state. Transport padding, the static profile selector and the test opcodes are outside the logical width.
