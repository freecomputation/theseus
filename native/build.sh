#!/bin/sh
# Build a static 32-bit Linux program independently of either host kernel.
set -eu
src=$(pwd)/native
z=$(realpath "$ZLIB")
d=$1
(cd "$z" && sha256sum -c "$OLDPWD/runtime/sources.sha256" --quiet)
mkdir -p "$d"
cd "$d"
mkdir -p c32/sys
for f in limits.h stdio.h string.h stdlib.h fcntl.h sys/types.h assert.h; do
    cp "$src/libc.h" "c32/$f"
done
gcc -m32 -ffreestanding -Os -fno-stack-protector -fno-pie -fno-builtin \
    -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections \
    -mno-mmx -mno-sse -msoft-float -DNO_STRERROR -nostdinc \
    -Ic32 -isystem "$(gcc -print-file-name=include)" -I"$z" \
    -nostdlib -static -no-pie -Wl,--build-id=none,--gc-sections,-Ttext-segment=0x10000 \
    "$src/start.S" "$src/libc.c" "$z/examples/zpipe.c" \
    "$z"/adler32.c "$z"/crc32.c "$z"/deflate.c "$z"/trees.c "$z"/zutil.c \
    "$z"/inflate.c "$z"/inftrees.c "$z"/inffast.c -o zpipe.elf
python3 "$src/fixture.py"
