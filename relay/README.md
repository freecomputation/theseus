# tcp continuity across linux and netbsd

a linux client vm kept one kernel tcp socket open while the server vm
alternated between linux 6.12.107 and netbsd 11.1 on amd64. each trial
completed six reports across five os changes. the client observed one
syn, one syn-ack, no reset and no fin through the final exchange.

| trial | first os | client port | checksum over 196,608 bytes |
| --- | --- | ---: | ---: |
| [cold](results/cold/) | linux | 38555 | 399249343 |
| [cold reverse](results/cold-reverse/) | netbsd | 50099 | 1626815667 |
| [warm](results/warm/) | linux | 45931 | 2916574298 |
| [warm reverse](results/warm-reverse/) | netbsd | 42389 | 4293267139 |

## what crosses the boundary

the server runs the [pinned cksum profile](../preempt/README.md).
each client challenge replaces the first 16 bytes of the next 32 kib
input block. the client supplies the first challenge after connecting
and a fresh one after each report. the last reply closes the sequence
of receipts. new random inputs and challenges change the checksum.

the compatibility runtime saves the native stack, registers and next
instruction inside the checksum loop. a new process resumes that frame
after the switch. the 8 mib work disk carries the frame, theseus-ccm
records and a 55-byte checkpoint for the [userspace tcp endpoint](../internal/wire/).
the [linux client](../witness/) uses a private serial ip link. each
handoff waits for the peer's complete reply, with no outstanding
application data. this test does not transfer an arbitrary kernel
socket or measure uninterrupted service. the qemu host stays running.

- cold runs write the next os choice to disk and reboot the server vm
  through grub. the server receives no host commands during the trial.
- warm runs boot both systems in preparation. the controller restores
  the selected idle image at each handoff, checks the work disk and
  rejects qmp resets during the workload. execution pauses on restore.

## check the four captures

from the repository root with python 3.10 or newer, gzip support,
make and a posix `cksum` utility, run

```sh
make replay
python3 -m unittest relay.evidence_test
```

replay checks the boot sequence, both logs and the compressed journal.
it reconstructs inputs, checks live checksum operands, evaluates the
ccm program and compares the final output with the local utility. it
also tests 22 altered copies per trial, including rewritten port and
sequence numbers with recomputed checksums. replay never boots guests
or executes saved frames. these checks establish
consistency of the recorded evidence, not independent replication.

## run fresh trials

use the [stock prerequisites](../stock/README.md) and [dual boot
setup](../docs/swap.md). the matching linux module tree must also
provide `kernel/drivers/net/tun.ko.xz`. run one pair at a time on a
trusted test host. the server and client need 512 and 192 mib of guest
ram respectively. use only the disposable disks created by the runner.

```sh
make preempt
python3 -u -m relay.run --save build/cold
python3 -u -m relay.run --first netbsd --save build/cold-reverse
python3 -u -m relay.run --warm --save build/warm
python3 -u -m relay.run --warm --first netbsd --save build/warm-reverse
```

each save path must be new. omit `--save` to discard the capture.
the live harness also checks the go ccm reference and runs rejection
tests against modified copies of each completed journal.
