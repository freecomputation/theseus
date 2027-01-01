# experiment 19 · recovery on the restarted processor

[engineering paper](Theseus.pdf) · [guest code](slots.h) · [captured runs](results/)

CPU 0 publishes three identical 512-byte headers before releasing CPU 1.
On entry CPU 1 optionally injects a fault, saves the three images for
inspection, chooses an exact matching pair and repairs the slots.
The normal digest, checkpoint and frame checks still apply. Linux has
halted. CPU 0 issues the startup interrupt and parks without handling a
retry. QMP samples the parked CPU after selection. The test hook establishes
the injection point in code, not via a simultaneous external measurement.

| slot | injection on CPU 1 | expected result |
| --- | --- | --- |
| 0 | none | normal completion |
| 1 | primary byte 103, bit 0 | repair from B and C |
| 2 | B byte 103, bit 0 | repair from A and C |
| 3 | C byte 103, bit 0 | repair from A and B |
| 4 | primary byte 103 and B byte 104, bit 0 | halt before scrub |

Case 1 also damages the first staging attempt on CPU 0. The retry from
live state precedes replication. Case 4 is a separate console-only CCM run
with no monitor, network or native workload. The other cases include a TCP
peer, a native checksum and the entire reclamation scan.

## replay and reproduce

Run from the repository root. Replay requires Python 3.10+, gcc, make and
POSIX cksum. For live runs use the [Linux build inputs](../retirecpu/README.md#reproduce)
with QEMU 10.0.13 TCG and matching Linux 6.12.107 cloud amd64 modules.

```sh
make check-quorum
out=$(mktemp -d)
for i in 0 1 2 3 4; do
    python3 -um quorum.run "$i" "$out/slot$i.json" || exit 1
done
python3 -m quorum.verify "$out"
```

The host C test uses the same selector and tries every single-bit change
in each slot. The replay checker independently constructs the expected
header from the trial identity and the reference computation, compares
the pre-vote trace and reads all three final copies. It also checks 31
altered captures across the five cases. The trace is guest-written.
One emulated memory domain holds all slots. No claim is made for a failed
startup, correlated faults, arbitrary Linux applications or physical hardware.
