/* Multiboot v1 loader. No part of the loader runs after the first jump. */
.section .boot,"ax"
#ifdef STANDALONE
.long 0x1badb002, 2, -(0x1badb002+2)
#else
.long 0x1badb002, 0, -0x1badb002
#endif
.global boot
boot:
    cli
    cld
#ifdef STANDALONE
    cmp $0x2badb002,%eax
    jne 9f
    testl $1,(%ebx)
    jz 9f
    cmpl $15360,8(%ebx)
    jae 8f
9:  hlt
    jmp 9b
8:
#endif
    mov $0x600000,%edi
    mov $4096,%ecx
    xor %eax,%eax
    rep stosl
    mov $0x110000,%esi
    mov $0x200000,%edi
    mov $16384,%ecx
    rep movsl
    mov $0x200000,%eax
#ifdef EXPERIMENT
    xor %edx,%edx
#endif
    jmp *%eax
.org 0x10000
.incbin "alpha.bin"
.org 0x20000
.incbin "beta.bin"
.org 0x30000
.incbin "machine.bin"
.org 0x40000
.incbin "stream.bin"
.org 0x50000
.incbin "manifest"

#ifdef NATIVE
.org 0x60000
#include "../native/native.inc"
#endif
