#define stock_prepare trap_prepare
#include "../runtime/start.S"
.text
.global set_handler, arm_trace, restore_cpu
set_handler:
    mov $5,%edi
    mov $action,%esi
    xor %edx,%edx
#ifdef NETBSD
    mov $sigreturn,%r10
    mov $2,%r8
    mov $340,%eax
    syscall
    jc fail
#else
    mov $8,%r10
    mov $13,%eax
    syscall
    test %eax,%eax
    jnz fail
#endif
    ret
fail:
    mov $102,%edi
    jmp quit
.org 416
sigreturn:
#ifdef NETBSD
    mov %r15,%rdi
    mov $308,%eax
#else
    mov $15,%eax
#endif
    syscall
    jmp fail
.org 448
handler:
#ifdef NETBSD
    lea 56(%rdx),%rdi
    lea 272(%rdx),%rsi
#else
    lea 40(%rdx),%rdi
    mov 224(%rdx),%rsi
#endif
    jmp stepped
.org 480
arm_trace:
    pushfq
    orq $0x100,(%rsp)
    popfq
    ret
restore_cpu:
    fxrstor64 arena+256
    pushq arena+112
    popfq
    mov arena+120,%rax
    mov arena+128,%rbx
    mov arena+136,%rcx
    mov arena+144,%rdx
    mov arena+152,%rdi
    mov arena+160,%rsi
    mov arena+168,%rbp
    mov arena+176,%r8
    mov arena+184,%r9
    mov arena+192,%r10
    mov arena+200,%r11
    mov arena+208,%r12
    mov arena+216,%r13
    mov arena+224,%r14
    mov arena+232,%r15
    mov arena+8,%rsp
    jmp *arena+104
.section .rodata
.balign 8
action:
    .quad handler
#ifdef NETBSD
    .quad 0,0,0x40
#else
    .quad 0x4000004,sigreturn,0
#endif
/* RIP FLAGS RSP RAX RBX RCX RDX RDI RSI RBP R8..R15 */
.global order
order:
#ifdef NETBSD
    .byte 21,23,24,14,13,3,2,0,1,12,4,5,6,7,8,9,10,11
#else
    .byte 16,17,15,13,11,14,12,8,9,10,0,1,2,3,4,5,6,7
#endif
