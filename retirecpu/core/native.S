/* Execute the same pinned amd64 runtime as Linux with a deliberately
   small syscall surface. The GDT's 32-bit entries also permit return
   to the receiver after the utility exits. */
.set root,BASE+0x30000
.set work,BASE+0xc0000
.set frame,BASE+0x40000
.set tail,BASE+0x1f0000
.text
.code32
.global enter64
enter64:
    pushal
    mov %esp,work
    sgdt work+112
    lgdt wideptr
    mov %cr0,%eax
    mov %eax,work+16
    mov %cr4,%eax
    mov %eax,work+20
    or $0x620,%eax      /* PAE, OSFXSR and OSXMMEXCPT */
    mov %eax,%cr4
    mov %cr3,%eax
    mov %eax,work+24
    mov $root,%eax
    mov %eax,%cr3
    mov $0xc0000080,%ecx
    rdmsr
    mov %eax,work+48
    or $0x901,%eax      /* NX, long mode, syscall */
    wrmsr
    inc %ecx
    mov $0x00100028,%edx /* STAR: kernel 40/48, SYSRET user 35/27 */
    xor %eax,%eax
    wrmsr
    inc %ecx
    xor %edx,%edx
    mov $service,%eax
    wrmsr
    mov $0xc0000084,%ecx
    mov $0x40700,%eax
    wrmsr
    mov work+16,%eax
    and $~12,%eax
    or $0x80010002,%eax
    mov %eax,%cr0
    ljmp $40,$wide

.code64
wide:
    mov $0x1b,%eax
    mov %ax,%ds
    mov %ax,%es
    pushq $0x1b
    pushq $0x6a7f00
    pushq $2
    pushq $0x23
    pushq $0x40102e
    iretq

/* SYSCALL leaves RSP unchanged. Switch to private supervisor space
   before touching the stack or the user-provided buffer. */
service:
    mov %rsp,work+8
    mov $work+4096,%esp
    push %r11
    push %rcx
    push %rdi
    push %rsi
    cld
    cmp $60,%rax
    je finish
    cmp $9,%rax
    je fixture
    /* Only the 512 KiB user arena may be an I/O destination/source. */
    cmp $0x608000,%rsi
    jb bad
    cmp $0x688000,%rsi
    jae bad
    mov $0x688000,%ecx
    sub %rsi,%rcx
    cmp %rcx,%rdx
    ja bad
    cmp $1,%rax
    je output
    test %rax,%rax
    jnz bad
    test %rdi,%rdi
    jz input
    cmp $3,%rdi
    jne bad
    cmp $0x608000,%rsi
    jne bad
    cmp $524288,%rdx
    jne bad
    incl work+44
    mov %rsi,%rdi
    mov $frame,%esi
    jmp transfer
input:
    cmp $16384,%rdx
    jne bad
    mov work+32,%eax
    cmp $16384,%eax
    ja bad
    addl $16384,work+32
    mov %rsi,%rdi
    lea tail(%rax),%rsi
transfer:
    mov %rdx,%rcx
    rep movsb
    mov %rdx,%rax
    jmp done
output:
    cmp $1,%rdi
    jne bad
    cmp $1,%rdx
    jne bad
    mov work+36,%ecx
    cmp $17,%ecx
    jae bad
    mov (%rsi),%al
    mov %al,work+64(%rcx)
    incl work+36
    mov $1,%eax
    jmp done
fixture:
    /* The file-backed mapping is already present and read-only. */
    cmp $0x600000,%rdi
    jne bad
    cmp $32768,%rsi
    jne bad
    cmp $5,%rdx
    jne bad
    cmp $18,%r10
    jne bad
    cmp $5,%r8
    jne bad
    test %r9,%r9
    jne bad
    incl work+40
    mov %rdi,%rax
done:
    pop %rsi
    pop %rdi
    pop %rcx
    pop %r11
    mov work+8,%rsp
    sysretq
bad:
    mov $255,%edi
finish:
    mov %edi,work+28
    pushq $8
    mov $back,%eax
    push %rax
    lretq

.code32
back:
    mov $16,%eax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    mov work+16,%eax
    mov %eax,%cr0
    mov $0xc0000080,%ecx
    mov work+48,%eax
    xor %edx,%edx
    wrmsr
    mov work+24,%eax
    mov %eax,%cr3
    mov work+20,%eax
    mov %eax,%cr4
    lgdt work+112
    mov work,%esp
    popal
    ret

.section .rodata
.balign 8
widegdt:
    .quad 0,0x00cf9b000000ffff,0x00cf93000000ffff
    .quad 0x00cff3000000ffff,0x00affb000000ffff
    .quad 0x00af9b000000ffff,0x00cf93000000ffff
wideptr:
    .word 55
    .long widegdt
.global profile,utility
profile:
    .incbin "../linux/runtime",0x1000,0x3020
utility:
    .incbin "../linux/cksum",0,32768
.section .note.GNU-stack,"",@progbits
