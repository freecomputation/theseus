# theseus

can a computation keep running as the systems beneath it change?

this repository brings together [theseus-ccm](https://github.com/freecomputation/theseus-ccm)
and [theseus-csm](https://github.com/freecomputation/theseus-csm).
ccm supplies the reference computation and checkpoint format. csm
supplies the guest handoff tools and swappable block driver.

## milestone 8 · an application without checkpoint code

the first target is the upstream zlib example zpipe on linux and netbsd
amd64. keep the application and compression library sources unchanged.
link them with a small runtime that can suspend at a standard input
read and resume the same call in a new process on another kernel.

the receiving guest must continue using only the saved state and new
input. compare the assembled compressed stream byte for byte with a
single uninterrupted run and decompress it independently. reject stale
grants and damaged images before resuming.

this is a source-compatible experiment. arbitrary prebuilt executables,
asynchronous capture and uninterrupted service are outside this first test.
