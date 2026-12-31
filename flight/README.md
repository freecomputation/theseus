# tcp queues across 100 direct os handoffs

one linux tcp socket exchanges 101 requests and 101 reports with the
[freestanding server](../host/README.md). alpha and beta replace each
other 100 times. each exchange includes a 40-step slice of the ccm
program, except the last three steps. a second ring 3 task processes
one unpredictable challenge on each dispatch. each report commits to
the prior report, the kernel and root, the ccm state, the current
challenge and the rolling stream value.

## what is outstanding

after the opening hello, the [client](peer_linux.go) keeps one extra
request in the pipeline. the [server](wire.c) retains this input until
the **next** kernel runs. immediately after transmitting a report, the
sender hands off without reading the matching tcp acknowledgment. its
sealed state includes the exact 69 report bytes, their sequence number,
both sequence cursors and the next 32-byte challenge. this happens on
each of the 100 jumps. the successor consumes the queued input and
processes acknowledgments. on a timeout it retransmits the retained
segment with its original sequence number. only the last report drains
in the sending kernel.

the [serial link](run.py) records every complete ipv4 frame with a
monotonic timestamp. it drops the first copies of reports 1, 25, 50,
75 and 100 and client challenges 18, 52 and 88. it never generates
either endpoint's packets. the client uses the normal linux tcp stack
through tun. the server uses a bounded, single-connection implementation
over a private slip uart.

- in the [monitored trial](results/) the link can hold returning packets
  until the new kernel has erased the old slot. qmp samples the active
  cpu registers, binary and whole empty slot 101 times without stopping
  the vm. the gate releases the held frames after each sample.
- in the [ungated trial](ungated/) the same losses apply without holding
  any returning frames. only the first and last images are sampled. an
  ack can already be on the return wire during the transfer. the sending
  tcp endpoint has yet to process it.

| observation | monitored | ungated |
| --- | ---: | ---: |
| client port | 37951 | 52035 |
| reports / handoffs | 101 / 100 | 101 / 100 |
| request / report bytes delivered | 3239 / 6969 | 3239 / 6969 |
| repeated server / client data segments | 6 / 3 | 5 / 3 |
| held frames | 78 | 0 |
| median peer read gap (µs) | 148616 | 140545 |
| 99th percentile gap (µs) | 801421 | 695644 |
| maximum gap (µs) | 1406936 | 945891 |

each trial recorded one syn and one syn-ack, zero rst or fin, zero vm
resets and no missing or duplicated application records. the 100 gaps
per trial are measured in linux between complete reads. they include
emulation, scheduling, retransmissions, serial delays, instrumentation
and work by both endpoints. they do not isolate the duration of a jump.

## reproduce

from the repository root, check the captures without qemu.

```sh
python3 -m flight.verify flight/results flight/ungated
python3 -m unittest flight.verify_test
```

the [verifier](verify.py) checks the handshake and four-tuple,
checksums, tcp byte sequences, acknowledgments, repeats, link faults,
queued data lengths, monitor samples, ccm instructions, rolling stream
and chained reports. the tests reject 22 altered copies per trial.

for live tests use the [host prerequisites](../host/README.md#reproduce)
and choose fresh paths. each invocation builds and launches a new pair
of disposable qemu machines and replays the evidence.

```sh
python3 -u -m flight.run --save build/monitored
python3 -u -m flight.run --ungated --save build/ungated
python3 -u -m flight.run --ungated --no-loss --save build/control
```

this fixture has fixed records and bounded queues. it tests one
purpose-built server endpoint, not general linux socket migration or
the replacement of the physical operating system below qemu.
