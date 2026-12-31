#!/bin/sh
# Build one read-only BIOS CD. Never write to a block device.
set -eu
d=${1:?new empty build directory}
if [ -e "$d" ]; then
    test -d "$d" && test -z "$(ls -A "$d")" || { echo "build directory must be empty" >&2; exit 1; }
else
    mkdir -p "$d"
fi
STANDALONE=1 EXPERIMENT=1 INJECT=1 HOLD=0 NATIVE=1 FLIGHT=0 sh host/build.sh "$d"
grub-file --is-x86-multiboot "$d/host.elf"
mkdir "$d/cd"
cp "$d/host.elf" "$d/cd/host.elf"
cat >"$d/early.cfg" <<'GRUB'
terminal_output console
multiboot (cd)/host.elf
boot
GRUB
grub-script-check "$d/early.cfg"
grub-mkimage -O i386-pc-eltorito -d "${GRUB_DIR:-/usr/lib/grub/i386-pc}" \
    -c "$d/early.cfg" -p '(cd)/grub' -o "$d/cd/grub.img" \
    biosdisk iso9660 normal terminal multiboot boot
xorriso -as mkisofs -V THESEUS -o "$d/boot.iso" -b grub.img -no-emul-boot \
    -boot-load-size 4 -boot-info-table "$d/cd"
