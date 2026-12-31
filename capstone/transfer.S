.text
.global enter_candidate,return_path,invalid_opcode,deadline
enter_candidate:
    pushal
    mov %esp,suspended
    mov $1,%edx
    jmp *36(%esp)
return_path:
    cli
    cld
    mov %cr0,%eax
    and $0x7fffffff,%eax
    mov %eax,%cr0
    xor %eax,%eax
    mov %eax,%cr3
    mov suspended,%esp
    popal
    ret
invalid_opcode:
    pushl $6
    call reject
    ud2
deadline:
    pushl $32
    call reject
    ud2
.bss
suspended: .long 0
