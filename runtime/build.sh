#!/bin/sh
set -eu
z=${ZLIB:?set ZLIB to an extracted zlib 1.3.1 source tree}
out=$1
mkdir -p "$out"
(cd "$z" && sha256sum -c "$OLDPWD/runtime/sources.sha256")
(
 cd "$out"
 gcc -O2 -ffreestanding -fno-pie -fno-stack-protector -fno-builtin -I"$z" -c \
  "$OLDPWD/runtime/io.c" "$z/examples/zpipe.c" "$z"/adler32.c "$z"/crc32.c \
  "$z"/deflate.c "$z"/trees.c "$z"/zutil.c "$z"/inflate.c "$z"/inftrees.c "$z"/inffast.c
 for os in linux netbsd; do
  gcc -D"$(echo "$os"|tr a-z A-Z)" -nostdlib -static -no-pie \
   -Wl,--build-id=none,-Ttext=0x401000,-Tdata=0x500000,-Tbss=0x510000 \
   "$OLDPWD/runtime/start.S" ./*.o -o "app-$os"
  for sec in text rodata data; do
   objcopy -j ".$sec" -O binary "app-$os" "$os.$sec"
  done
  nm -n "app-$os" |awk '$3=="arena" {print $1}' >"$os.base"
 done
 cmp linux.base netbsd.base
 cmp linux.data netbsd.data
 cmp linux.rodata netbsd.rodata
 start=$(nm app-linux | awk '$3=="_start" {print "0x"$1}')
 cmp -n "$((start-0x401000+256))" linux.text netbsd.text
 cmp -i "$((start-0x401000+352))" linux.text netbsd.text
 gcc -O2 -I"$z" "$z/examples/zpipe.c" "$z"/adler32.c "$z"/crc32.c \
  "$z"/deflate.c "$z"/trees.c "$z"/zutil.c "$z"/inflate.c "$z"/inftrees.c "$z"/inffast.c -o reference
)
