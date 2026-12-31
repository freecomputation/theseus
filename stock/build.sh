#!/bin/sh
set -eu
: "${BASE:?set BASE to the extracted NetBSD 11.1 amd64 base set}"
(cd "$BASE/usr/bin" && sha256sum -c "$OLDPWD/stock/fixtures.sha256")
for app in wc cksum; do
 out=build/$app
 mkdir -p "$out"
 python3 stock/profile.py "$BASE/usr/bin/$app" >"$out/profile.h"
 gcc -DSTOCK -O2 -ffreestanding -fno-pie -fno-stack-protector -fno-builtin -I"$out" -c stock/abi.c -o "$out/abi.o"
 for os in linux netbsd; do
  gcc -DSTOCK -D"$(echo "$os"|tr a-z A-Z)" -nostdlib -static -no-pie \
    -Wl,--build-id=none,-Ttext=0x401000,-Tdata=0x500000,-Tbss=0x600000 \
    runtime/start.S stock/map.S "$out/abi.o" -o "$out/$os"
  nm -n "$out/$os" |awk '$3=="arena"{print $1}' >"$out/$os.base"
 done
 cmp "$out/linux.base" "$out/netbsd.base"
done
