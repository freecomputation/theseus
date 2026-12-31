ENTRY(entry)
PHDRS { code PT_LOAD FLAGS(5); ram PT_LOAD FLAGS(6); }
SECTIONS {
 . = origin;
 .text : { *(.entry) *(.text*) *(.rodata*) } :code
 .data : { *(.data*) } :ram
 .bss : { *(.bss*) *(COMMON) } :ram
 ASSERT(. < origin + 0x10000, "kernel exceeds image slot")
 /DISCARD/ : { *(.note*) *(.eh_frame*) *(.comment*) }
}
