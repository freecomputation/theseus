#!/bin/sh
set -eu
src=$PWD
mkdir -p build
d=$(mktemp -d "$src/build/iso.XXXXXXXX")
trap 'rm -rf "$d"' EXIT
cd "$d"
cc32() {
    gcc -m32 -march=i686 -Os -ffreestanding -fno-stack-protector -fno-pie \
        -fno-builtin -mno-sse -mno-mmx -Wall -Wextra -Werror -Wno-unused-function \
        -DBASE=0x10000 -I"$src/host" -c "$@"
}
cc32 -DCCM "$src/host/tasks.S"
objcopy -j .text -O binary tasks.o task.bin
test "$(wc -c <task.bin)" -le 4096
objcopy -I binary -O elf32-i386 -B i386 task.bin task.o
: > beta.root
cc32 "$src/host/entry.S" "$src/boot/kernel.c"
ld -m elf_i386 -z noexecstack --defsym=origin=0x10000 -T "$src/host/kernel.ld" \
    -o kernel.elf entry.o kernel.o task.o
objcopy -O binary kernel.elf kernel.bin
as --32 "$src/boot/start.S" -o start.o
ld -m elf_i386 -Ttext 0x7c00 -e start --oformat binary -o start.bin start.o
test "$(wc -c <start.bin)" -eq 512
mkdir cd
cat start.bin kernel.bin >cd/boot.img
test "$(wc -c <cd/boot.img)" -le 16384 || { echo "boot image overflow" >&2; exit 1; }
truncate -s 16384 cd/boot.img
export SOURCE_DATE_EPOCH=1704067200
xorriso -as mkisofs -quiet -V THESEUS -o theseus.iso -b boot.img \
    -no-emul-boot -boot-load-size 32 --set_all_file_dates 2024010100000000 cd
mv theseus.iso "$src/build/theseus.iso"
