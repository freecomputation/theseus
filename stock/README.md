# milestone 8 · prebuilt application track

run the exact amd64 wc and cksum files from the netbsd 11.1 base set
on both linux and netbsd. preserve the active call chain across input
reads without rebuilding, relinking or editing the utilities.

## acceptance criteria

- pin the two files by sha256 and check that both guests use identical
  executable bytes. only the runtime may differ between systems.
- transfer each utility in both directions. keep the checkpoint, input
  and output receipts tied to the ccm generation. reject changed state.
- compare results with the original utilities run directly on netbsd
  and an independent host calculation. exercise boundaries inside words
  and checksum blocks. rerun the zpipe tests.

this track targets two specific executables with a small compatibility
runtime. it does not attempt general migration of arbitrary processes.

## reproduce

follow the [sibling checkout and guest setup](../docs/run.md). zlib is
only needed for the original compression experiment. set BASE to the
extracted netbsd 11.1 amd64 base set with the exact [pinned files](fixtures.sha256).
the host needs gnu readelf, gcc, coreutils including cksum, go, python
and the paired qemu tools. from the project root run

```sh
make stock
make stock-vm
make retire
```

the first command runs five linux tests per utility plus go checks. the
second includes those checks, two paired trials and a separate fault
trial. the third starts six guests in sequence. streams use random
data, so expect different counts and checksums on each run.

## which code actually runs

the two application files come directly from the netbsd base set. the
build and the guest check their sha256 values. the build does not
compile either utility, modify its file or link its code into the runtime.
instead, each test profile supplies the locations of the program's
entry into main, read-only segments, mutable data and library imports
for exactly one accepted file.

the [runtime](abi.c) maps the utility's native instructions from its
file with read and execute permissions. the kernel maps them over space
reserved at link time in the runtime. the application gets a separate
writable data area in the existing 512 kib checkpoint. imported library
addresses are resolved locally. the compatibility path starts at main,
bypassing normal executable startup. its small c library interface
supports the stdin-only paths under test. wc uses ascii text and default
line, word and byte counting. cksum uses the default posix crc mode.
no counting or crc algorithm is supplied by the runtime.

when the current input ends, the runtime suspends at a read call.
the checkpoint holds the call stack, preserved registers, writable
utility data and io counters. the upper 384 kib are available to the
stack because wc uses large automatic buffers. each resumed process
maps the same local executable and restores the call. the controller
checks that the stack contains an address in the utility's text range.
this is a consistency check, not proof of the complete call chain.

## comparison and ownership

in each paired trial, netbsd executes the original utility once through
its own normal loader and libc on the entire input. the host separately
counts the ascii text in python or invokes the host cksum utility.
the direct output must match the host expectation before migration.
the receiving runtime sees its own chunk. it does not receive reference
output. paired guests share a disk containing all six inputs.

the ccm digest chain binds the fixture tag and executable hash to
the current image, input commitments, output fragment and counters.
the controller verifies each commit against a paced ccm reference and
checks the final ccm result against a continuous run. one trusted
controller grants execution. both paired guests have disk access.

## retiring the source

[retire.py](../retire.py) runs cksum through six separate qemu instances.
each receives a fresh zero-filled scratch disk containing a single
checkpoint and one raw input chunk. the checkpoint includes commitments
to all chunks and may retain prior input bytes in application buffers.
after the guest publishes a successor, the supervisor terminates qemu,
waits for exit, reads the disk and unlinks it. it verifies the successor
before booting the next kernel. the two guests never overlap.

the controller, build artifacts and reference input remain available on
the host. the test retires the sender after a successful save. it does
not model a crash during a save, preserve a pid, migrate a live socket,
or change the host kernel. never run this trusted experiment with
untrusted binaries or imported checkpoint files.
