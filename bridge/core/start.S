/* Linux's x86-64 kexec entry uses an identity mapping. Establish a
   flat 32-bit GDT before entering the existing theseus i386 code. */
.section .first,"ax"
.globl first
.code64
first:
    cli
    cld
    mov $(BASE+0x20000),%esp
    lgdt flatptr(%rip)
    pushq $8
    mov $compat,%eax
    pushq %rax
    lretq
.code32
compat:
    mov $16,%eax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    mov %ax,%fs
    mov %ax,%gs
    mov %cr0,%eax
    and $0x7fffffff,%eax
    mov %eax,%cr0
    mov $0xc0000080,%ecx
    rdmsr
    and $0xfffff6ff,%eax
    wrmsr
    xor %eax,%eax
    mov %eax,%cr4
    mov %eax,%cr3
    jmp entry
.balign 8
flat:
    .quad 0,0x00cf9a000000ffff,0x00cf92000000ffff
flatptr:
    .word 23
    .long flat,0
.section .rodata,"a"
.global task
task:
    .incbin "task.bin"
.global task_end
task_end:
.section .note.GNU-stack,"",@progbits
