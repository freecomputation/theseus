# milestone 8 · first application trial

[guest output](trial.log) · [test procedure](run.md) · [design](design.md)

on 2026-12-31, [theseus 06c1a6c](https://github.com/freecomputation/theseus/commit/06c1a6c97a32a30c7c4bcbc8171b7c3608ad6bb5)
passed `make vm` on an amd64 linux host with gcc 14.2.0, go 1.24.4
and qemu 10.0.13 under tcg. guest kernels were linux
6.12.107+deb13-cloud-amd64 and netbsd 11.1 generic. the log starts
at the first guest banner. the source manifest includes zpipe and
zlib 1.3.1 inputs.

| first guest | vcpus each | input pattern | input bytes | compressed bytes | transfers |
| --- | ---: | --- | ---: | ---: | ---: |
| linux | 1 | random | 196,232 | 196,298 | 5 |
| netbsd | 2 | repeating within chunks | 196,232 | 26,151 | 5 |

each trial produced one stream identical to a normal uninterrupted
zpipe run over its own input. a separate decoder recovered every byte.
input is randomized on each invocation. output sizes and hashes can vary.

the twelve commits included twelve user-space driver swaps. ten transfers
carried a 512 kib arena across kernels. the final process of each trial
exited normally. each final ccm snapshot matched all 136 bytes of the
continuous reference. both runs rejected wrong owners, wrong parent
digests and replay.

a third pair booted on the second trial’s state with faults
introduced offline. netbsd rejected a changed input byte. linux rejected
a corrupted arena and an inconsistent checkpoint mirror. all 8,388,608
bytes of that disk were unchanged after the rejections.

twenty-five local split-stream cases passed. ten race-enabled runs of
the go frame checks passed separately. go vet passed for linux and netbsd.

this demonstrates source-level portability with a custom runtime and a
pause in a standard read. it does not demonstrate transparent migration
of a stock executable, general recovery after power loss or a host kernel
change. each guest keeps its own kernel and each slice uses a new process.
