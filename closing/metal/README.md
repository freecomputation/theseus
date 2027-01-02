# Testing the service on separate Linux computers

**Physical status — unverified.** This procedure tests the Experiment 48 application across two machines. The [exchange kernel](../../exchange/kernel.rs) uses fixed memory locations and privileged port operations intended for a disposable QEMU machine. Keep that kernel in QEMU. The steps below run ordinary processes and leave installed boot configurations alone.

The [native Rust adapter](native.rs) includes the original [guest service](../../future/guest.rs) and [task transitions](../../equivalence/model.rs). It uses standard input and output, a ten-word process buffer, and deterministic arithmetic replay in place of the kernel's serial driver, memory mapping and prefix table. The other computer runs the [Linux C service](../../future/init.c) as a normal process. Both hosts remain running. The controller forwards exported labels and checks the [paired-guest suite](../../future/testing.md). Its full test record stays on the controller.

## Software test

From the Theseus repository root on Linux, use Python 3.10 or later, GCC and a recent stable Rust compiler. No Python packages or QEMU are needed here.

```sh
python3 -B closing/metal/test.py --rust
```

This builds both programs in a temporary directory and uses two pseudo-terminals. Without `--rust`, the same test uses two copies of the C program. The harness checks rejection of a regular file as a serial port and an unexpected startup banner. Both variants require all 36,230 exchanges to agree byte for byte with the [recorded QEMU transcript](../../future/trace.tsv.gz). Neither variant can establish that a physical link worked.

## Optional bench trial

Use three Linux computers with the same repository revision. Assign one controller, one Rust target and one C target. Run everything as an ordinary user with existing access to the adapters. Use two separate, compatible USB serial links. For example, connect two USB-to-RS-232 adapters with a null-modem cable for each link, one adapter at the controller and the other at its target. Use dedicated ports, free of login consoles, modems and other services. Check each adapter's identity and assigned path locally. Do not attach a test port to a production console. The examples below use shell variables for the selected adapters.

The [controller](serial_trial.py) accepts Linux USB serial character devices named `ttyUSBn` or `ttyACMn`, including stable symlinks resolving to those names. It configures 115200 baud, 8 data bits, no parity, one stop bit and no flow control. Opening an adapter may toggle control lines. The script restores terminal settings on normal exit. It waits for both expected greetings before sending commands. These greetings check the wiring. They provide no authentication.

1. On each computer record the exact checkout and environment. Build the appropriate binary on each target in its own fresh directory.

```sh
git rev-parse HEAD
git status --short
uname -srmo
python3 --version
work=$(mktemp -d)
```

On the Rust target run

```sh
rustc --version
rustc --edition=2021 -C overflow-checks=yes -O closing/metal/native.rs -o "$work/service"
sha256sum "$work/service"
```

On the C target run

```sh
gcc --version
gcc -O2 -Wall -Wextra -Werror future/init.c -o "$work/service"
sha256sum "$work/service"
```

2. In Bash on the controller set `RUST_PORT` and `C_PORT` to the two respective adapter paths. Start the controller first. Wait for the ready message.

```sh
set -o pipefail
python3 -B -u closing/metal/serial_trial.py run "$RUST_PORT" "$C_PORT" "$work/trial.tsv" 2>&1 | tee "$work/log.txt"
```

3. On **each target**, set `PORT` to that target's dedicated adapter. Start both services promptly. The controller allows 180 seconds per greeting and eight seconds per command reply.

```sh
python3 -B closing/metal/serial_trial.py serve "$PORT" "$work/service"
```

4. When the controller finishes, record its exit status and stop both services with Ctrl-C. Keep failed records. A timeout, wrong response, partial trace or mismatch is a failed trial. Use a fresh directory and restart both services before a repeat. On the controller recheck the saved trial.

```sh
python3 -B future/audit.py "$work/trial.tsv"
gzip -dc future/trace.tsv.gz | cmp - "$work/trial.tsv"
sha256sum "$work/trial.tsv"
```

## What counts as evidence

Keep the controller log, raw trial, exit status, date, revision, build options, binary hashes, target models, OS versions, adapter models, wiring, and an operator record identifying two distinct physical targets. Omit personal identifiers and serial numbers from public reports. Preserve any deviations from these steps. A matching trace alone cannot identify the computer or transport.

A pass would show that these two native processes preserved the declared replies across 3,600 alternating transfers on those machines. It would leave physical kernel boot, loss of mains power, storage durability, network sessions, stale writers and recovery after an unannounced crash untested. The serial controller tests the paired runs only. The [fresh-boot tests](../../future/cold.py) use QEMU.

## Run the closing crash suite on a known Linux host

For the Experiment 49 workload itself, the following is an additional local, nonprivileged test. Use a fresh checkout on a spare Linux host or in a VM. It uses temporary application directories and deliberately terminates only its own disposable publishers and services. No physical serial device is needed.

```sh
set -eu
work=$(mktemp -d)
uname -sm
rustc --version
gcc --version
python3 -B closing/metal/hosted.py "$work/native.jsonl"
sha256sum "$work/native.jsonl"
python3 -B closing/compare.py
```

The first Python command checks the new native result using the independent replay. The second compares the three archived traces. To compare a newly recorded x86-64 run with the other two archives, pass the three paths explicitly.

```sh
python3 -B closing/compare.py closing/evidence/faults.jsonl.gz "$work/native.jsonl" closing/evidence/arm.jsonl.gz
```

Keep the new file, build and machine provenance, standard output and exit status. On a known physical host this establishes a native user-process test on that host. Both programs still rely on the host kernel and storage. Do not infer that a power cut is safe. A physical kernel handoff requires a board-specific boot path, independently recorded boot events, a separately powered observer and recovery tests on disposable storage. This procedure does not perform that operation.
