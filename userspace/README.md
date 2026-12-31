# userspace replacement with a queued tcp record

a single linux guest replaces its root filesystem and pid 1 executable
while a theseus-ccm worker lives through the change. this tests the
operating system hosting the worker. the linux kernel stays resident.
the physical host and its filesystems are outside the experiment.

## reproduction

use the [sibling repositories](../docs/run.md), an amd64 debian build
environment with gcc, static libc development files, dash, gnu uname
and the standard amd64 glibc paths. set `KERNEL` to the trusted linux
bzimage, `BUSYBOX` to the static binary and `QEMU` to qemu-system-x86_64.
the network and tmpfs support from the debian cloud kernel suffice.
from the repository root run

```sh
python3 -u -m userspace.run
```

the harness builds ordinary files in a temporary directory. it attaches
no disk, shared filesystem, network card or monitor. all mounts and
network operations run in the 192 mib guest. qemu exits on reboot and
the harness terminates the guest after the test. never run the init
programs or the boot script directly on a host.

## observed boundary

1. the initramfs creates two tmpfs roots and enters root a with
   busybox switch_root. the first init launches one ccm worker from a
   separate tmpfs. the worker connects to loopback tcp exactly once.
   the listener closes after accept.
2. after two records, pid 1 requests the third. it waits with poll and
   a 136-byte receive threshold. it checks the accepted socket inode,
   established state and kernel receive queue length without reading
   the response.
3. pid 1 moves /dev, /proc and /run to the second root, calls pivot_root,
   and execs the second init. a pipe carries the old root id, socket
   inode, child pid and boot id. the pipe carries no application bytes.
   the replacement init unmounts the old root normally and checks the
   new root, shell, kernel boot id and accepted socket before reading.
4. root b uses dash and gnu uname with glibc. its init reads the queued
   record and requests three more. the worker checks its own root
   identity on every request. its ccm state stays in memory throughout.
   the host compares all six 136-byte records against a separate python
   evaluation of the 4,003-step program.

the protocol pauses at a request boundary. the established socket and
its queued data survive in the unchanged kernel. the experiment covers
a pair of minimal, purpose-built roots and one controlled worker. it
does not establish full distribution upgrades, replacement of the
kernel, link continuity for external peers or zero service latency.

## results

| separate trial | guest kernel | root device | worker pid | socket inode | queued bytes before and after |
| --- | --- | --- | ---: | ---: | ---: |
| [a](run-a.log) | 6.12.107+deb13-cloud-amd64 | 22 → 23 | 143 | 331 | 136 |
| [b](run-b.log) | 6.12.117+deb13-cloud-amd64 | 22 → 23 | 142 | 331 | 136 |

in both trials the kernel release and boot id stayed constant within
the trial. each worker reached 4,003 steps. the identical socket inode
number across different trials is incidental. the check compares
the two observations within each boot.

to check the saved logs and reject six altered copies per trial with
python alone, run

```sh
python3 -m userspace.run --check userspace/run-a.log userspace/run-b.log
```

the controls change the boot id, socket inode, queue depth, third
payload, worker pid and destination root. these are consistency checks
on transcripts from a trusted harness.
