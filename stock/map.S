/* Read-only, file-backed text from the verified fixture on descriptor 5.
   MAP_PRIVATE | MAP_FIXED replaces only our reserved 32 KiB range. */
.text
.global map_fixture
map_fixture:
    mov $5,%edx
    mov $18,%r10d
    mov $5,%r8d
    xor %r9d,%r9d
#ifdef NETBSD
    mov $197,%eax
    push $0
    push $0
    syscall
    pop %r11
    pop %r11
    jc 1f
    ret
1:  xor %eax,%eax
#else
    mov $9,%eax
    syscall
#endif
    ret
.org 64
.section .note.GNU-stack,"",@progbits

.bss
.balign 4096
.skip 32768
.global arena
arena: .skip 524288
