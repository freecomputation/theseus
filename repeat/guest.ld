ENTRY(boot)
PHDRS { code PT_LOAD FLAGS(5); ram PT_LOAD FLAGS(6); }
SECTIONS {
  . = 0x100000;
  .text : { KEEP(*(.boot)) KEEP(*(.entry)) *(.text*) *(.rodata*) } :code
  . = ALIGN(0x1000);
  .data : { *(.data*) *(.got*) } :ram
  .bss : { *(.bss*) *(COMMON) } :ram
  ASSERT(. < 0x200000, "overlap with startup scratch source")
  /DISCARD/ : { *(.note*) *(.eh_frame*) *(.comment*) }
}
