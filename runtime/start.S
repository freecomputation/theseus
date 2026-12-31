#ifdef NETBSD
.section .note.netbsd.ident,"a",@note
.balign 4
.long 7,4,1
.asciz "NetBSD"
.balign 4
.long 700000000
#endif
.text
.global _start, suspend_read, read_fd, write_fd, quit
_start:
    mov (%rsp),%rdi
    dec %rdi
#ifdef STOCK
    call stock_prepare
#else
    call prepare
#endif
    test %eax,%eax
    jnz resume
    mov $arena+524288,%esp
    mov $1,%edi
    xor %esi,%esi
    call main
    mov %eax,%edi
    jmp quit

/* A normal SysV call boundary preserves the nonvolatile registers.
   Use the loader's stack for import and a separate stack for export. */
suspend_read:
    mov %rsp,arena+8
    mov %rbx,arena+16
    mov %rbp,arena+24
    mov %r12,arena+32
    mov %r13,arena+40
    mov %r14,arena+48
    mov %r15,arena+56
    mov $scratch+16384,%esp
    call publish
    ud2
resume:
    mov arena+16,%rbx
    mov arena+24,%rbp
    mov arena+32,%r12
    mov arena+40,%r13
    mov arena+48,%r14
    mov arena+56,%r15
    mov arena+8,%rsp
    ret

/* Fixed offsets leave all application and saved return addresses identical. */
.org 256
read_fd:
#ifdef NETBSD
    mov $3,%eax
    syscall
    jnc 1f
    neg %rax
1:
#else
    xor %eax,%eax
    syscall
#endif
    ret
.org 288
write_fd:
#ifdef NETBSD
    mov $4,%eax
    syscall
    jnc 1f
    neg %rax
1:
#else
    mov $1,%eax
    syscall
#endif
    ret
.org 320
quit:
#ifdef NETBSD
    mov $1,%eax
#else
    mov $60,%eax
#endif
    syscall
    ud2
.org 352
.section .note.GNU-stack,"",@progbits
