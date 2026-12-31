ENTRY(boot)
SECTIONS {
 . = 0x100000;
 .boot : { *(.boot) }
}
