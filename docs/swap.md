# milestone 9 · whole guest os replacement

## experiment

can one virtual machine replace its kernel, root environment and running
userspace five times during one computation? the same qemu process must
stay alive. only one guest can execute at a time. the controller must
verify each destination before releasing the next generation.

## reproduce

start with the [stock setup](../stock/README.md). this target builds
its own dual boot cd. provide the uncompressed netbsd generic amd64
kernel, a matching linux module tree and grub bios modules. install
xz, grub-mkimage, grub-script-check and xorriso. the linux test kernel
has virtio pci built in and virtio_blk as an xz compressed module.

```sh
export NETBSD_KERNEL=/path/to/netbsd
export MODULES=/path/to/lib/modules/linux-release
export GRUB_DIR=/usr/lib/grub/i386-pc
make swap
```

use private disposable guest images only. the controller captures
each idle guest once before either has processed a request. it uses
a firmware reset to stage the second guest. on each subsequent change
it stops the virtual cpu and loads a prepared image through qmp. the
usb root overlay stores the snapshots. linux runs from an initramfs.
the private virtio work disk is deliberately outside the snapshot set.
there is no guest network. never use these snapshots for live network
credentials, unique randomness, clock continuity or real disks.

the restored guest answers a fresh random challenge over the serial
console using its own busybox or shell file. this catches stale replies
and wrong images in the trusted harness. it provides no adversarial
attestation. the host retains the parent digest and checks each complete
journal record against an independent theseus-ccm execution.

the guest also reads its kernel release through linux procfs or netbsd
sysctl. the response must match the serial boot banner. each restore
must leave all 8 mib of the work disk unchanged. qmp reset events during
the workload fail the run. the host checks for a running vm before
accepting the switch. any failed check aborts the trial and discards
the vm. five local tests inject failures in these checks.

## workloads

- `make swap` runs wc starting on linux with one vcpu and cksum
  starting on netbsd with two. each uses a fresh vm and six commits.
  the native netbsd reference and wrong-owner tests run before the
  first commit. these setup steps account for extra image loads.
- `make swap-stream` uses the [zlib build](run.md) and incompressible
  random input. it additionally switches away and back after the third
  commit before replaying the old grant. the sender must reject that
  replay even though all its in-memory knowledge of the commit is gone.
  the host checks every compressed prefix and the final decompression.

the snapshots replace all guest memory, kernel and userspace together.
only the supported workload crosses the boundary. its next process
resumes at a read through the compatibility runtime. no arbitrary
processes, sockets, guest clocks or pending device transactions are
transferred. qemu, the host controller and the work disk remain
necessary. the host os stays in place.

## reading the logs

the [utility log](swap-stock.log) and [compression log](swap-stream.log)
start after image construction. the test host used qemu 10.0.13 with
tcg, 512 mib ram and no guest network. times use the host monotonic
clock from the stop request to the guest reply, excluding disk comparison,
grant processing and application resumption. they include the userspace
challenge. trials overlapped on a shared host. these are observed restore
times, not latency guarantees.

count changes between consecutive commit lines to measure application
handoffs. each run has five. count restored lines to include initial
owner checks and deliberate extra switches. each driver replacement
takes place inside a generation before the next os swap. the reset
events printed during setup precede application execution.

| workload | first owner | vcpus | restores | result |
| --- | --- | ---: | ---: | --- |
| wc | linux | 1 | 6 | 6,875 lines, 23,643 words, 196,232 bytes |
| cksum | netbsd | 2 | 7 | 4072382984 over 196,232 bytes |
| zpipe | linux | 1 | 8 | 196,298 compressed bytes, exact round trip |

all 21 restores passed the disk and guest checks. median time to a
verified reply was 1.647 seconds, ranging from 0.765 to 2.832 seconds.
all three runs matched all 136 bytes of their uninterrupted ccm state.
