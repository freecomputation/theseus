/* El Torito loads 32 sectors at 0000:7c00. Keep everything below 1 MiB. */
.section .text
.code16
.global start
start:
    cli
    cld
    xor %ax,%ax
    mov %ax,%ds
    mov %ax,%ss
    mov $0x7c00,%sp
    mov $3,%ax
    int $0x10
    cli
    cld
    xor %ax,%ax
    mov %ax,%ds
    lgdt descriptor
    mov %cr0,%eax
    or $1,%eax
    mov %eax,%cr0
    ljmpl $8,$protected
.code32
protected:
    mov $16,%eax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    mov %ax,%ss
    mov $0x10000,%edi
    xor %eax,%eax
    mov $16384,%ecx
    rep stosl
    mov $0x7e00,%esi
    mov $0x10000,%edi
    mov $3968,%ecx
    rep movsl
    mov $0x10000,%eax
    jmp *%eax
.align 8
gdt:
    .quad 0,0x00cf9a000000ffff,0x00cf92000000ffff
descriptor:
    .word 23
    .long gdt
.org 510
.word 0xaa55
