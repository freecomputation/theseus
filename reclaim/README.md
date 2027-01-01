# milestone 18 · reclaim guest memory

[watch the 80-second terminal run](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-ram-reuse-720p.mp4) · [asciicast](theseus-ram-reuse.cast) · [recorded measurements](results/recorded.json)

**the page that held the linux page-table root was clear when the
computation finished.** in the recording, linux halted with its
paging root at guest physical address `0x02370000`. the observer
read 55 present entries there. after the handoff, the entire page
was zero. the same processor had completed the computation under
theseus, answered the original tcp client and resumed a native
checksum program using memory formerly assigned to linux.

## watch the handoff

- **0:00** · the terminal starts a linux tcp client and a two-processor
  server vm. a test build damages one bit of the first staged copy.
- **0:40** · linux hands off the ccm state at step 777. the observer
  samples cpu 1 halted with interrupts masked. theseus on cpu 0
  rejects the damaged copy at step 1,554 and retries from live state.
- **0:42** · the observer checks the paging root while cpu 1 is still
  halted. cpu 0 restarts cpu 1 and parks. cpu 1 checks the transferred
  state, clears 255 MiB and reads back every word before reuse.
- **0:45** · the computation finishes at step 4,003 with sum 500,500.
  the client receives report two on the original connection. the
  suspended netbsd amd64 cksum program finishes with `1806120726 65536`.
- **1:00** · a second command verifies the saved record and prints
  the physical map. the [closing quote](../demo/quote.txt) appears at 1:14.

the [recorder](../demo/record.py) captures a real bash terminal.
the video preserves elapsed time. the [archive check](archive.py)
matches the displayed results to the recorded trial.

## what changed

the [previous experiment](../autonomous/) reclaimed a virtual cpu
while leaving linux memory in place. this variant reuses the
[high ram entry](../retirecpu/boot.py) from the guest's e820 map.
the range starts at 1 MiB and ends immediately before 256 MiB. all
65,280 pages are 4 KiB. cpu 0 keeps its interpreter in reserved
memory until the per-processor restart. only the restarted cpu 1
can enter the [clear and readback loop](ram.h), with paging off
and cr3 clear. a readback mismatch stops execution.

| guest physical range, inclusive | pages | final use |
| --- | ---: | --- |
| `0x00100000–0x003fffff` | 768 | zero |
| `0x00400000–0x0049ffff` | 160 | [native user arena](../retirecpu/core/native.h) |
| `0x004a0000–0x00ffffff` | 2,912 | zero |
| `0x01000000–0x01004fff` | 5 | [ring 3 ccm interpreter, program and registers](../retirecpu/core/kernel.c) |
| `0x01005000–0x0fffffff` | 61,435 | zero |

the [observer](watch.py) reads cpu 1's former linux paging root
using the sampled cr3 value, with the low 12 bits masked. it checks
the processor is still halted at the same registers after the read.
the root must be in a span that will be free at the end of the trial.
this lets the verifier compare a populated page with a zero page.

after both processors park, the [memory reader](memory.py) reads
the entire range in chunks up to 8 MiB. register samples bracket
the scan. the capture stores three span digests, the old root
entries and selected workload evidence. the [offline checks](verify.py)
recompute the zero digests, reconstruct all five interpreter pages
from the final state and check the three native counters. they also
verify the physical address and permissions of all 160 arena mappings.
the first 128 entries have both accessed and dirty bits set, consistent
with importing the 512 KiB frame. the archive omits the raw arena.

## vm trials

| linux and evidence | first checkpoint copy | final step | cksum over 65,536 bytes | tcp report gap |
| --- | --- | ---: | ---: | ---: |
| [6.12.107](results/full-107.json) | intact | 5,351 | 2656184265 | 4.806591 s |
| [6.12.117](results/full-117.json) | intact | 5,863 | 2172732450 | 6.265689 s |
| [6.12.107](results/retry-107.json) | rejected and retried | 16,387 | 1082177696 | 4.221894 s |
| [6.12.117](results/retry-117.json) | rejected and retried | 8,711 | 3357345474 | 5.625185 s |
| [6.12.107, recorded](results/recorded.json) | rejected and retried | 4,003 | 1806120726 | 4.229920 s |

each row uses a fresh input. every checksum matched an independent
run. each client used one linux kernel socket. the server moved
user-space tcp state from go to c. the private serial traces contain
one handshake, two reports and no fin or reset. the intervals include
deliberate observation waits, memory clearing, computation, scheduling
and transport. they measure the gap between complete reports.

a [sixth trial](failures/dirty.json) set the last 32-bit word of the
range to one after clearing. the receiver reported a dirty page and
stopped before dispatching the final computation. this standalone
test has console evidence only. the six archived trials include
479 offline rejection checks.

## scope

the linux guest cooperates. theseus already occupies a reserved
region when linux halts. cpu 1 is reinitialized with init and a
startup ipi. there is no machine reboot, kexec or external permission
to advance. the [console protocol](../autonomous/README.md#what-authorizes-the-transfer)
includes a delay after the linux halt message. the observed trials
independently sample the halted processor. the message alone cannot
guarantee a hardware halt.

the first MiB, receiver memory, bootstrap vector and shared pci
mailbox remain outside the clear operation. 165 pages are used by
the two workloads. 65,115 pages are zero and unallocated at the
last scan. this fixed layout has no general allocator or dma handoff.
the experiment covers a diskless qemu pc, a specific ccm program and
one [native runtime profile](../retirecpu/core/README.md). arbitrary
processes, a physical host and recovery after a failed restart
remain open.

## reproduce

run from the repository root with python 3.10+ and posix `cksum`.

```sh
make check-reclaim
python3 -m reclaim.inspect reclaim/results/recorded.json
```

for new runs use the [vm build inputs](../retirecpu/README.md#reproduce).
supply a new output path for every capture. the recorded setup used
qemu 10.0.13 tcg, gcc 14.2 and binutils 2.44. select a matching
kernel and module tree for each linux build.

```sh
python3 -um reclaim.run --initial 1337 -o build/full.json
python3 -um reclaim.run --initial 4096 --retry -o build/retry.json
python3 -m reclaim.verify build/full.json build/retry.json
python3 -um reclaim.refuse --save build/dirty.json
python3 -m reclaim.refuse --check build/dirty.json
```

to record a new session, leave `build/ram.json` unused. the renderer
requires dm mono and ffmpeg with libass and libx264.

```sh
python3 -um demo.record --reclaim build/session.cast
python3 -m capstone.film --cast build/session.cast build/session.mp4
```

> “The operating system is a temporary condition of a computation’s existence.”
>
> — freecomputation
