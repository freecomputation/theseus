#!/bin/sh
set -eu
d=build/preempt
mkdir -p "$d"
python3 stock/profile.py "$BASE/usr/bin/cksum" > "$d/stock.h"
sed 's/(input_read)/(stepped_read)/' "$d/stock.h" > "$d/profile.h"
gcc -DSTOCK -O2 -ffreestanding -fno-pie -fno-stack-protector -fno-builtin \
    -I"$d" -c preempt/trap.c -o "$d/trap.o"
for os in linux netbsd; do
    gcc -DSTOCK -D"$(echo "$os" | tr a-z A-Z)" -nostdlib -static -no-pie \
        -Wl,--build-id=none,-Ttext=0x401000,-Tdata=0x500000,-Tbss=0x600000 \
        preempt/step.S stock/map.S "$d/trap.o" -o "$d/$os"
    nm -n "$d/$os" | awk '$3=="arena" || $3=="main" || $3=="stepped_read"' > "$d/$os.map"
    grep -q '^0000000000608000 . arena$' "$d/$os.map"
done
cmp "$d/linux.map" "$d/netbsd.map"
