# theseus

can a computation keep running as the systems beneath it change?

theseus tests that question with two sibling projects.
[theseus-ccm](https://github.com/freecomputation/theseus-ccm) provides
the checkpointed reference computation.
[theseus-csm](https://github.com/freecomputation/theseus-csm) provides
the virtual machines, checkpoint records and swappable block driver.

## milestone 8 · native compression across linux and netbsd

the first experiment moves a running compression job between linux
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

this experiment removes application-defined checkpoints from the
[previous native task](https://github.com/freecomputation/theseus-csm/tree/main/integration/continuation).
it still requires a custom link step, fixed addresses and a supported
input boundary. the old process exits, both kernels remain up and a
new local process resumes the suspended call. execution pauses.

the next research question is whether a separately built, unchanged
executable can make the same crossing without the special runtime.

## license

[gnu affero general public license v3](LICENSE). upstream inputs retain
their own licensing terms and are supplied separately.
