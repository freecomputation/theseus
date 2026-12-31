/* Linux i386 process startup. The initial stack contains argc and argv. */
.section .text
.global _start
_start:
    xor %ebp,%ebp
    pop %eax
    mov %esp,%edx
    and $-16,%esp
    sub $8,%esp
    push %edx
    push %eax
    call main
    mov %eax,%ebx
    mov $1,%eax
    int $0x80
    ud2
.section .note.GNU-stack,"",@progbits
