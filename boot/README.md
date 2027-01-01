# Booting Theseus

[Download theseus.iso](https://raw.githubusercontent.com/freecomputation/theseus/main/downloads/theseus.iso)
 · [SHA-256](../downloads/theseus.iso.sha256)

Boot this read-only CD on an x86 PC virtual machine with legacy BIOS,
one CPU, 64 MiB of RAM and a PS/2 keyboard. No hard disk is needed.
The kernel runs in 32-bit protected mode. UEFI and physical PCs are untested.

## QEMU

From the directory containing the downloaded ISO, open a graphical console.

```sh
qemu-system-x86_64 -m 64 -boot d -cdrom theseus.iso -nic none
```

For a terminal session use COM1.

```sh
qemu-system-x86_64 -m 64 -boot d -cdrom theseus.iso -nic none -nographic
```

Type `help` at the `theseus>` prompt. The following sequence runs the
existing ring-3 CCM program, which sums the integers from 1 through 1,000.

```text
theseus> step
step 777  pc 5  sum 175279  ready
theseus> save
saved step 777  pc 5  sum 175279  ready
theseus> run
step 4003  pc 6  sum 500500  complete
theseus> reset
step 0  pc 0  sum 0  ready
theseus> restore
restored step 777  pc 5  sum 175279  ready
theseus> run
step 4003  pc 6  sum 500500  complete
```

`status` shows the current task. `step` runs until the next yield or
completion. `save` replaces the single RAM checkpoint, including the user
registers, stack and data segment. `reset` restarts only the task.
`reboot` restarts the VM and discards the checkpoint. `halt` stops the
CPU. Close QEMU's window or use Ctrl-a then x in the terminal to exit.

## Build and test

From the repository root, use GCC with freestanding i686 code generation,
GNU binutils, make, truncate and xorriso. Tests use Python 3.10+ and QEMU
with TCG. Set QEMU to an alternate emulator path if needed.

```sh
make iso
make check-iso
sha256sum -c downloads/theseus.iso.sha256
python3 -m boot.test downloads/theseus.iso
```

The build writes `build/theseus.iso`. The boot catalog requests 32 sectors
of 512 bytes. The first sector initializes VGA and protected mode and
copies the remaining 15,872 bytes to 0x10000. The build rejects overflow.
The kernel uses the existing Theseus descriptor tables, user dispatch,
interrupt return path and CCM interpreter. It polls VGA keyboard and COM1
input, so an idle guest can consume a host CPU.

The tests boot the CD with qemu32 and max CPUs using serial input, then
Core 2 Duo and qemu64 using emulated keyboard input with COM1 absent and
present respectively. They read VGA memory and check the final sum.
Serial trials also cover line editing, errors, checkpoint restoration,
reboot, loss of saved state and the halted processor.

This is a kernel console with a built-in task. It has no persistent
filesystem, arbitrary executable loader, network stack or installer.
The [kernel handoff CD](../bare/) and [processor recovery trials](../fence/)
remain separate experiments.
