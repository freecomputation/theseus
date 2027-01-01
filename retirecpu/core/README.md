# receiver on cpu 1

the bootstrap starts the receiver before entering linux on cpu 0.
the receiver installs its own descriptor tables, reads the bios-assigned
ivshmem address at pci 00:04.0 and signals readiness in private ram.
it then polls the commit marker. logging uses qemu debugcon at port
`0xe9`. the optional tcp endpoint takes over com2 only after adoption.

linux publishes the 512-byte header by writing `TCPU0001` last. the
receiver waits six billion tsc ticks before adoption. this delay gives
linux time to halt. it cannot prove a halt. the [runner](../run.py)
checks the cpu registers independently using qmp and rejects an early
adoption. a machine running arbitrary shutdown code could exceed the
delay. this procedure targets the disposable two-vcpu fixture.

| header bytes, inclusive | content |
| --- | --- |
| 0–7 | commit marker |
| 8–143 | ccm snapshot after 777 steps |
| 144–171 | seven-instruction program |
| 172 | native frame present |
| 173–204 | sha256 of 512 kib at bar2 offset 4096 |
| 205–259 | transferable tcp endpoint |
| 260–291 | digest of the linux report |
| 292 | tcp endpoint present |
| 293–479 | reserved zeroes |
| 480–511 | sha256 of bytes 8–479 |

the [interpreter](../../host/tasks.S) runs at ring 3 in protected mode
with separate code and data segments. it starts from the incoming ccm
registers and program counter. the receiver emits the next snapshot at
step 1554 and another at halt. in a tcp trial it sends the second report
using the final snapshot and the previous endpoint state.

## optional amd64 continuation

the build with a 32768-byte `tail` embeds the relevant bytes from
the linux guest's [compatibility runtime](../../preempt/) and pinned
netbsd `cksum`. the receiver retains the original frame for inspection,
maps a fresh user address space, switches to long mode and enters that
runtime at ring 3. its resume path imports the saved frame and returns
to the interrupted instruction at `0x602a9f` inside `crc_buf`. the
original stack still contains 16 kib of unprocessed input. the new
standard input supplies only the remaining 32 kib.

the [syscall handler](native.S) supports the pre-mapped executable,
frame and input reads, one-byte stdout writes and exit for this
specific program. execution returns to the 32-bit receiver to check
the exit status, byte counts and output format. the numerical
checksum is computed by the utility. this is a single trusted,
locally built application profile. never load external checkpoints.

| physical address | use |
| --- | --- |
| `0x12000000` | receiver image |
| `0x12020000` | ccm task and user memory |
| `0x12030000` | long-mode page tables |
| `0x12040000` | immutable copy of the incoming 512 kib frame |
| `0x120c0000` | syscall counters, output and supervisor stack |
| `0x120d0000` | runtime text and data |
| `0x120e0000` | read-only utility mapping |
| `0x120f0000` | ready flag for the bootstrap |
| `0x12100000` | working frame at user virtual address `0x608000` |
| `0x121f0000` | second half of the input |

the [memory reclamation variant](../../reclaim/) keeps the private
ccm task on cpu 0 until step 1,554. after restart, cpu 1 places the
task at `0x01000000` and the native working arena at `0x00400000`.
these addresses replace the task and working-frame rows above for
that processor only.
