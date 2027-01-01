ENTRY(entry)
PHDRS { code PT_LOAD FLAGS(5); }
SECTIONS {
    . = ORIGIN_ADDR;
    .multiboot : { KEEP(*(.multiboot)) } :code
    . = ORIGIN_ADDR + 4096;
    .text : {
        KEEP(*(.entry))
        *(.text*) *(.rodata*) *(.data*) *(.got*) *(.bss*)
    } :code
    ASSERT(. < ORIGIN_ADDR + 65536, "kernel too large")
    .pad ORIGIN_ADDR + 65535 : { BYTE(0) } :code
    /DISCARD/ : { *(.note*) *(.comment*) *(.eh_frame*) }
}
