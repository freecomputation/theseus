/* Included from host/boot.S immediately after .org 0x60000. */
.incbin "zpipe.elf"
.org 0x7f000
.incbin "native.meta"
.org 0x80000
.incbin "native.input"
