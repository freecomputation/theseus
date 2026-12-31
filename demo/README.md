# live terminal demonstration

[watch or download the mp4](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus-capstone-720p.mp4) · [raw terminal session](results/theseus.cast) · [three-kernel evidence](results/bridge.json) · [100-switch evidence](results/swap/)

the video is a 133-second recording of a bash session. the
[recorder](record.py) opens a real 88-column, 22-row pseudoterminal,
submits the commands and saves the echoed input and live output with
monotonic timestamps in asciicast v2 format. the commands build and
launch new disposable guests. both programs summarize data as it arrives.
the mp4 plays the terminal stream in black on white at original speed,
including the time spent building, booting, waiting and verifying.
it ends with `cat demo/quote.txt`. the [renderer](../capstone/film.py)
reads only terminal output and never executes commands from a cast.

## follow the recording

| time | what to check |
| --- | --- |
| 0:00 | qemu version and the first timed command |
| 0:35 | the linux kernel reports step 777. the native utility pauses at pc 0x602a9f |
| 0:39 | theseus runs to step 1554. the saved frame digest prefix still matches |
| 0:48 | netbsd resumes the utility. tcp port 37907 is unchanged and sequence numbers advance |
| 0:57 | a separate run builds alpha and beta and tests zpipe against linux |
| 1:33 | three candidate starts fail and the outgoing kernels recover automatically |
| 1:35 | every tenth handoff is printed. all 100 handoffs were checked |
| 2:00 | verified output, ccm state, tcp counts, vm reset count and elapsed time |
| 2:07 | the closing quotation appears in the terminal |

the first trial uses linux kexec, a software kernel restart. the same
ccm computation runs on all three kernels. netbsd cksum stays suspended
in the i386 stage. each server transfers its custom tcp endpoint at an
acknowledged boundary. the three report digests are abbreviated on
screen. the raw packet capture contains the complete values.

the second trial starts an independent tcp connection on port 48105.
two compatible kernel builds alternate without kexec or a vm reset.
the table samples multiples of ten, so every displayed transition goes
from beta to alpha. odd transitions in the log go from alpha to beta.
`out/in` counts bytes awaiting acknowledgment and queued for the next
kernel. `output` measures a separate compression stream in memory.
`old slot` reports the check of all 131,072 retired bytes.
the physical host remains in place in both trials.

## verify or reproduce

run these commands from the repository root. offline inspection requires
python 3.10+ and posix cksum. it verifies both machine captures and
compares the terminal receipts, tcp cursors, checksum, sampled rows,
final counts and quotation with the evidence. it checks consistency
and cannot authenticate a recording independently of its source.

```sh
python3 -m demo.verify
python3 -m capstone.film --compact new-copy.mp4
```

the second command uses ffmpeg with libass, libx264 and dm mono.
omit `--compact` for 1920 × 1080. the [raw cast](results/theseus.cast)
can also be played with asciinema.

for fresh runs use the [three-kernel prerequisites](../bridge/README.md#reproduce)
and the [native and network setup](../capstone/README.md#reproduce-and-inspect).
the two commands below start new vms and require unused paths
`build/bridge.json` and `build/swap`.

```sh
python3 -u -m demo.bridge
python3 -u -m demo.swap
```

to run both commands in a recorded terminal instead, start with the
same unused paths and use bash, clear and a linux pty.

```sh
python3 -m demo.record new.cast
python3 -m capstone.film --cast new.cast new.mp4
```

the qemu process ids, tcp ports, challenges, interrupted addresses and
times vary. the saved results refer to the specific session linked above.
