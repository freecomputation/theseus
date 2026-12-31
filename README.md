# theseus

[![A computation can outlive the operating system that started it.](downloads/theseus-quote.png)](downloads/theseus-quote.png)

[download the quote card (png)](https://freecomputation.org/downloads/theseus-quote.png)

can a computation keep running as the systems beneath it change?

theseus tests that question with two sibling projects.
[theseus-ccm](https://github.com/freecomputation/theseus-ccm) provides
the checkpointed reference computation.
[theseus-csm](https://github.com/freecomputation/theseus-csm) provides
the virtual machines, checkpoint records and swappable block driver.

## milestone 9 · replace the guest os in one vm

[how it works and how to run it](docs/swap.md) ·
[utility runs](docs/swap-stock.log) · [compression run](docs/swap-stream.log)

one amd64 vm switches between linux and netbsd during a computation.
each switch replaces the guest kernel, memory, root environment and
userspace with a prepared image. qemu pauses execution during the swap.
the new guest verifies the checkpoint on a separate work disk and
resumes the application at its next read.

in the compression run, the first linux guest produced 16,392 bytes
before the first switch. netbsd continued the same stream. after five
handoffs and an extra round trip to test replay rejection, the compressed
bytes matched an uninterrupted run exactly.

this requires a host controller and a supported application runtime.
it does not replace the host os or preserve arbitrary guest processes.

```sh
make swap
make swap-stream
```

## milestone 8 · stock netbsd executables

[results and guest logs](stock/results.md) · [reproduce the experiment](stock/README.md)

two prebuilt amd64 utilities from the netbsd 11.1 base set,
`wc` and `cksum`, run across linux and netbsd without changes to their
executable files. each job crosses kernels five times. the controller
checks the result against a normal run under netbsd and a separate
host calculation.

the compatibility runtime provides a narrow set of library calls for
each pinned binary. it saves the stack, live registers and writable
state when a read needs more input. a fresh process on the receiving
guest resumes that read. execution pauses during the transfer.

```sh
make stock-vm
make retire
```

the retirement test goes further. it stops and removes each sending
vm and its scratch disk before booting the next guest. a host
controller retains the verified checkpoint between guests.

## milestone 8 · native compression across linux and netbsd

the original experiment moves a running compression job between linux
and netbsd on amd64. it uses mark adler’s
[zpipe](https://github.com/madler/zlib/blob/v1.3.1/examples/zpipe.c)
and zlib 1.3.1 with unchanged source. the application calls ordinary
`fread` and `fwrite`. a small runtime handles the transfer when a
read needs more input.

the first handoff comes after 32,771 bytes. zpipe has already read
two 16 kib blocks and three bytes of a third. the next process must
finish that same read using the saved stack, heap, registers and
compression dictionary. six input chunks produce one compressed stream.
the test compares every output prefix with a continuous run and
decompresses the final stream to verify every input byte.

[results and logs](docs/results.md) · [run the tests](docs/run.md) ·
[how state moves](docs/design.md)

## scope

the compression experiment removes application-defined checkpoints from the
[previous native task](https://github.com/freecomputation/theseus-csm/tree/main/integration/continuation).
it still requires a custom link step, fixed addresses and a supported
input boundary. the old process exits, both kernels remain up and a
new local process resumes the suspended call. execution pauses.

the stock tests remove the application relink step. they still need
a specific profile for each binary, fixed addresses and a supported
input boundary. no test here migrates arbitrary software, swaps a
physical host kernel or preserves an active network connection.

## license

[gnu affero general public license v3](LICENSE). upstream inputs retain
their own licensing terms and are supplied separately.
