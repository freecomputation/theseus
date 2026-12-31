# interrupt the pinned cksum inside crc_buf

from the repository root, follow the [stock setup](../stock/README.md)
and run the local linux checks.

```sh
make stock
sh preempt/build.sh
python3 preempt/test.py
```

## where the process stops

the ordinary [stock profile](../stock/abi.c) yields when a read runs out
of data. this profile coalesces short reads into two 16 kib buffers per
generation. after filling the second buffer, the compatibility shim
sets the amd64 trap flag. the cpu delivers single-step traps through
the guest kernel. the signal handler inspects the saved instruction
pointer until it reaches the selected instruction in the utility's own
crc_buf loop. that instruction is next to execute. the process publishes
the frame and exits. if execution reaches another read instead, the run
fails. generation six finishes the computation without arming the trap.

these are five deliberate, repeatable instruction boundaries for the
pinned netbsd 11.1 amd64 executable. no timer or random interruption
is involved. the same code bytes run in both guests. the shim changes
the read binding and uses the stock loader, which bypasses normal
program startup and supplies a small subset of libc.

| frame | next pc | next instruction |
| --- | --- | --- |
| 1 | 0x602a9f | xor %edx,%eax |
| 2 | 0x602ac6 | xor 0x1c00(%rsi,%r12,4),%edx |
| 3 | 0x602b13 | xor 0x2c00(%rsi,%r12,4),%edx |
| 4 | 0x602b9f | mov %edx,%eax |
| 5 | 0x602ba8 | jne 0x602a9a |

subtract 0x600000 to compare these addresses with objdump output.
the fifth stop is between a compare and a conditional branch. the
local test flips the saved zero flag in an isolated copy outside the
journal. on 768 repetitions of bytes 0 through 255, this changes the
checksum from 1472809911 to 639218678 while leaving the reported byte
count at 196608. the normal journal checks the entire frame before use.

## saved state

within the existing 512 kib image, the actual stack pointer is at byte
8. additional little-endian words hold the next pc at 104, arithmetic
flags at 112, fifteen other general registers at 120 and the trap
count at 240. a 512 byte legacy floating point and sse image follows
at 256. the two signal adapters normalize their kernel register orders.
the new process restores the registers, stack and flags, then jumps
straight to the recorded instruction. the crc loop is integer code.
this test does not establish migration of avx, tls, file descriptors,
kernel signal state or multiple threads.

one generation accounts for 32768 input bytes read. some of these are
still pending in the saved stack buffer. use only trusted inputs and
locally generated state. this harness resumes native execution and
cannot safely consume untrusted checkpoints.
