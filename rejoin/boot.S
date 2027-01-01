/* Two-processor TCG pc. CPU 1 starts at 0x8000 for Linux, then
   at a separate reserved 0x9000 vector for theseus. */
.section .boot,"ax"
.long 0x1badb002, 0, -0x1badb002
.global boot
boot:
    cli
    cld
    cmpl $0x2badb002,%eax
    jne fail
    mov $0x6fff0,%esp
    mov $ap,%esi
    mov $0x8000,%edi
    mov $(ap_end-ap),%ecx
    rep movsb
    mov $second,%esi
    mov $0x9000,%edi
    mov $(second_end-second),%ecx
    rep movsb
    mov $0x200000,%esi
    mov $0x70000,%edi
    mov $2048,%ecx
    rep movsl
    movl $0,0x120f0000
    mov $0xc500,%eax
    call send
    mov $0x8500,%eax
    call send
    mov $0x608,%eax
    call send
    mov $0x12000000,%eax
    jmp *%eax
fail:
    cli
2:  hlt
    jmp 2b
send:
    movl $0x01000000,0xfee00310
    mov %eax,0xfee00300
3:  testl $4096,0xfee00300
    jnz 3b
    mov $10000,%ecx
4:  pause
    loop 4b
    ret
.code16
ap:
    cli
    cld
    lgdtl %cs:(apptr-ap)
    mov %cr0,%eax
    or $1,%eax
    mov %eax,%cr0
    ljmpl $8,$(0x8000+ap32-ap)
.code32
ap32:
    mov $16,%eax
    mov %ax,%ds
    mov %ax,%ss
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    mov $0x6fff0,%esp
6:  pause
    cmpl $1,0x120f0000
    jne 6b
    lgdt bootptr
    mov $24,%eax
    mov %ax,%ds
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    mov %ax,%ss
    mov $0x70000,%esi
    xor %ebx,%ebx
    xor %ebp,%ebp
    xor %edi,%edi
    ljmp $16,$0x1000000
.balign 8
bootgdt:
    .quad 0,0,0x00cf9b000000ffff,0x00cf93000000ffff
bootptr:
    .word 31
    .long bootgdt

.balign 8
apgdt:
    .quad 0,0x00cf9b000000ffff,0x00cf93000000ffff
apptr:
    .word 23
    .long (0x8000+apgdt-ap)
ap_end:
.code16
second:
    cli
    cld
    lgdtl %cs:(secondptr-second)
    mov %cr0,%eax
    or $1,%eax
    mov %eax,%cr0
    ljmpl $8,$(0x9000+second32-second)
.code32
second32:
    mov $16,%eax
    mov %ax,%ds
    mov %ax,%ss
    mov %ax,%es
    mov %ax,%fs
    mov %ax,%gs
    mov $0x12080000,%esp
    mov $0x12000000,%eax
    jmp *%eax
.balign 8
secondgdt:
    .quad 0,0x00cf9b000000ffff,0x00cf93000000ffff
secondptr:
    .word 23
    .long (0x9000+secondgdt-second)
second_end:
.section .note.GNU-stack,"",@progbits
