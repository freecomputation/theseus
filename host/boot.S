/* Multiboot v1 loader. No part of the loader runs after the first jump. */
.section .boot,"ax"
.long 0x1badb002, 0, -0x1badb002
.global boot
boot:
    cli
    cld
    mov $0x600000,%edi
    mov $4096,%ecx
    xor %eax,%eax
    rep stosl
    mov $0x110000,%esi
    mov $0x200000,%edi
    mov $16384,%ecx
    rep movsl
    mov $0x200000,%eax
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
