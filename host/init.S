/* Ring 3 init. The kernel returns the completed request mask in eax.
   Alpha prioritizes the ccm worker, beta the stream worker. */
#if !defined(ROLE) || (ROLE != 0 && ROLE != 1)
#error "set ROLE to 0 (alpha) or 1 (beta)"
#endif
.code32
.text
.globl _start
_start:
.Lschedule:
#if ROLE == 0
    test $1,%eax
    jz .Lccm
    test $2,%eax
    jz .Lstream
#else
    test $2,%eax
    jz .Lstream
    test $1,%eax
    jz .Lccm
#endif
    xor %eax,%eax
    int $0x80
    ud2
.Lccm:
    mov $1,%eax
    jmp .Lrequest
.Lstream:
    mov $2,%eax
.Lrequest:
    int $0x80
    jmp .Lschedule
.section .note.GNU-stack,"",@progbits
