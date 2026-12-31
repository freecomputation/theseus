/* Two real ring-3 programs, with separate code, data and stacks.
   Neither knows which privileged image is currently installed. */
.text
#ifdef CCM
/* Interpret the same 28-byte program as the Go reference, within the
   bounded 32-bit values of that one fixture. ESI=PC, EDI=step count. */
start:
#if defined(FLIGHT) || defined(STANDALONE)
    mov $40,%ebp
#else
    mov $777,%ebp
#endif
again:
    movzbl 64(,%esi,4),%eax
    movzbl 65(,%esi,4),%ecx
    movzwl 66(,%esi,4),%ebx
    xchg %bh,%bl
    movzbl %bh,%edx
    inc %edi
    cmp $7,%al
    je halt
    inc %esi
    cmp $1,%al
    je set
    cmp $5,%al
    je branch
    mov (,%edx,4),%edx
    cmp $2,%al
    je add
    cmp $3,%al
    je sub
    cmp $4,%al
    jne bad
    xor %edx,(,%ecx,4)
    jmp step
set:
    mov %ebx,(,%ecx,4)
    jmp step
branch:
    cmpl $0,(,%ecx,4)
    cmovne %ebx,%esi
    jmp step
add:
    add %edx,(,%ecx,4)
    jmp step
sub:
    sub %edx,(,%ecx,4)
step:
    dec %ebp
    jnz again
    int $0x80
    jmp start
halt:
    movl $1,16
    int $0x80
bad:
    ud2
#else
/* Hash the ordered stream of live client challenges with FNV-1a.
   The accumulator lives on the user stack between dispatches. */
    push $0x811c9dc5
next:
    pop %eax
    xor %ecx,%ecx
1:  movzbl (%ecx),%edx
    xor %edx,%eax
    imul $16777619,%eax,%eax
    inc %ecx
    cmp $32,%ecx
    jne 1b
    inc %edi
    push %eax
    int $0x80
    jmp next
#endif
