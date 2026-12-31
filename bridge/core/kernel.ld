ENTRY(first)
PHDRS { code PT_LOAD FLAGS(5); ram PT_LOAD FLAGS(6); }
SECTIONS {
 . = 0x6000000;
 .text : { *(.first) *(.entry) *(.text*) *(.rodata*) } :code
 .data : { *(.data*) } :ram
 .bss : { *(.bss*) *(COMMON) } :ram
 ASSERT(. < 0x6010000, "kernel too large")
 /DISCARD/ : { *(.note*) *(.eh_frame*) *(.comment*) }
}
