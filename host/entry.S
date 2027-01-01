/* Incoming kernel always starts with flat selectors and interrupts disabled.
   Ignore all outgoing stacks, including the previous TSS ring-0 stack. */
.section .entry,"ax"
.global entry
entry:
    cli
    cld
#if BASE == 0x200000
    /* Identity-mapped on entry from beta. Drop the outgoing page tables
       before the retired slot is erased. */
    mov %cr0,%eax
    and $0x7fffffff,%eax
    mov %eax,%cr0
    xor %eax,%eax
    mov %eax,%cr3
#endif
    mov $(BASE+0x20000),%esp
#ifdef START_MODE
    /* The BSP can still be polling on its original stack. */
    mov $1,%eax
    cpuid
    shr $24,%ebx
    test %ebx,%ebx
    jz 9f
    mov $(BASE+0xe0000),%esp
9:
#endif
#ifdef EXPERIMENT
    sub $12,%esp
    push %edx
#endif
    call kernel
    ud2

.text
.global tables,launch,yield_gate
tables:
    mov 4(%esp),%eax
    lgdt (%eax)
    ljmp $8,$1f
1:  mov $16,%eax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%ss
    mov %ax,%fs
    mov %ax,%gs
    mov 8(%esp),%eax
    lidt (%eax)
    mov $40,%eax
    ltr %ax
    ret

/* launch and yield_gate form a synchronous context switch. Each task
   returns to the same user CS/SS offsets under either kernel's own GDT. */
launch:
    pushal
    mov %esp,ksp
    mov 36(%esp),%eax
    mov %eax,frame
    mov %eax,%esp
    mov $35,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    popal
    iret
#ifdef NATIVE
.global preempt_gate,irq
.bss
irq: .long 0
.text
preempt_gate:
    pushal
    mov $16,%ax
    mov %ax,%ds
#ifdef STANDALONE
    movl $1,irq
#else
    movl $32,irq
#endif
    jmp save_task
#endif
yield_gate:
    pushal
save_task:
    cld
    mov $16,%ax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    mov frame,%edi
    mov %esp,%esi
    mov $13,%ecx
    rep movsl
    mov ksp,%esp
    popal
    ret
.bss
ksp: .long 0
frame: .long 0
.section .note.GNU-stack,"",@progbits

.section .rodata.root,"a"
.align 4
.global rootfs
rootfs:
#if BASE == 0x200000
    .incbin "alpha.root"
#else
    .incbin "beta.root"
#endif

#ifdef EXPERIMENT
#include "../capstone/transfer.S"
#endif
