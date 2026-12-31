# how state moves

## a native read spans two kernels

the [runtime](../runtime/io.c) implements a narrow subset of c library
operations for one single-threaded zpipe compression job. the
[build](../runtime/build.sh) compiles the same unedited zpipe and zlib
sources for both guests. the application calls standard functions and
has no save or resume routine. fixed-address static elf programs have
matching code and data layouts. the build compares their common text
outside the syscall adapters and checks the data sections and arena
address. netbsd also receives its elf identification note.

each child receives just its current chunk on stdin. the controller
preloads all chunks in the private shared disk, so the guest agents
are trusted to supply the right chunk. when stdin closes during a
nonfinal read, the runtime preserves how many bytes that call already
read. the [assembly boundary](../runtime/start.S) records the stack
pointer and the six nonvolatile amd64 system v registers. the return
address is on the stack. export runs on a separate scratch stack.

the child writes a 512 kib image to descriptor 4 and exits with code
75. the receiving agent supplies that image on descriptor 3 of a new
child. the loader restores the arena, switches stacks and returns
inside the suspended read. it skips application startup on this path.
the final child delivers actual eof to zpipe and must exit with code 0.
the controller concatenates output fragments in generation order.

| arena region | contents |
| --- | --- |
| first 4 kib | format marker, stack pointer, preserved registers, allocator and stream counters |
| 4 to 384 kib | bounded allocation area including zlib dictionary and pending data |
| 384 to 512 kib | downward-growing stack including the partial read buffer |

the allocator does not reclaim space within a job. the heap and stack
budgets cover this workload only. the runtime assumes no additional
mutable globals that need migration. it does not claim a general libc
implementation or support for arbitrary native programs.

## one grant per turn

the [controller](../trial.py) gives one guest the expected generation
and parent digest. a slot starts at (generation + 1) mib on the private
nvme disk. its first two pages mirror the csm record. its third page
binds the application image, output fragment, cumulative counters and
the lengths and hashes of all six input chunks. the three regions for
the image, output and next input begin at 16, 600 and 800 kib within
the slot.

the [agent](../vm/main.go) checks the parent, role, checkpoint and
input. it advances the real ccm evaluator alongside zpipe. ccm runs a
separate deterministic program. its snapshot alone cannot resume
zpipe. the agent flushes the application data before publishing the
record with a v1 to v2 csm driver swap during the write. the controller
checks each generation against a paced ccm session and the final
snapshot against an independent continuous session. it also checks
every compressed prefix against a normal zpipe process.

## trust and failure boundaries

the host serializes grants. both guests can access the disk and no
hardware fence excludes a malicious writer. the images contain native
return addresses and plaintext application memory. use only checkpoints
created in the same private trial by the same trusted build. digests
detect accidental changes and do not authenticate arbitrary input.
there is no public image importer.

a nonempty successor header blocks replay. an interrupted write before
header publication can leave orphaned data. failed trials stop and
discard the disk. durable failover, exactly-once external effects,
arbitrary suspension points, threads, signals, sockets and migration
of stock prebuilt binaries remain open work.
