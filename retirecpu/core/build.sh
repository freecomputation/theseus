#!/bin/sh
set -eu
src=$(pwd)
d=$1
mkdir -p "$d/receiver"
cd "$d/receiver"
cc32() {
    gcc -m32 -DBASE=0x12000000 -ffreestanding -fno-stack-protector -fno-pie \
        -fno-builtin -O2 -Wall -Wextra -Werror -Wno-unused-function \
        -mno-sse -mno-mmx -I"$src/host" -c "$@"
}
cc32 -DCCM "$src/host/tasks.S"
objcopy -j .text -O binary tasks.o task.bin
test "$(wc -c <task.bin)" -le 4096
objcopy -I binary -O elf32-i386 -B i386 task.bin task.o
# entry.S expects a root image that is unused on this receiver.
: > beta.root
cc32 -DBRIDGE "$src/host/wire.c"
native=
if [ -f ../tail ]; then
    test "$(wc -c <../tail)" -eq 32768
    # The receiver maps only this exact utility and a bounded runtime layout.
    awk '$2=="cksum" {print $1 "  ../linux/cksum"}' "$src/stock/fixtures.sha256" | sha256sum -c --quiet -
    python3 - <<'CHECK'
from pathlib import Path
import struct
data = Path("../linux/runtime").read_bytes()
entry, phoff = struct.unpack_from("<QQ", data, 24)
stride, n = struct.unpack_from("<HH", data, 54)
if data[:6]!=b"\x7fELF\x02\x01" or entry!=0x40102e or stride!=56 or len(data)<0x4020:
    raise SystemExit("unexpected amd64 runtime")
layout = {0x400000:(0,4096), 0x401000:(0x1000,8192), 0x403000:(0x3000,4096),
          0x500000:(0x4000,32), 0x600000:(0,0x9f000)}
for i in range(n):
    kind, _, off, addr, _, size, span, _ = struct.unpack_from("<II6Q",data,phoff+stride*i)
    if kind==1:
        expected, limit = layout.pop(addr, (-1,0))
        if off!=expected or span>limit or size!=(0 if addr==0x600000 else span):
            raise SystemExit("unexpected amd64 runtime layout")
if layout:
    raise SystemExit("missing amd64 runtime segments")
CHECK
    cc32 "$src/retirecpu/core/native.S"
    native=native.o
fi
rejoin=
if [ -f ../rejoin ]; then rejoin=-DREJOIN; fi
auto=
if [ -f ../autonomous ]; then
    test -n "$rejoin"
    auto=-DAUTONOMOUS
    if grep -qx retry ../autonomous; then auto="$auto -DDAMAGED_COPY"; fi
fi
if [ -f ../reclaim ]; then
    test -n "$auto"
    auto="$auto -DRECLAIM"
    if [ -f ../slot ]; then
        slot=$(cat ../slot)
        case "$slot" in [0-4]) auto="$auto -DSLOT_FAULT=$slot" ;; *) exit 1 ;; esac
    fi
    if grep -qx dirty ../reclaim; then auto="$auto -DDIRTY_PAGE"; fi
fi
if [ -f ../startup ]; then
    test -n "$auto" && test ! -f ../reclaim && test ! -f ../tcp && test -z "$native" || exit 1
    mode=$(cat ../startup)
    case "$mode" in [0-2]) auto="$auto -DSTART_MODE=$mode" ;; *) exit 1 ;; esac
fi
cc32 $auto $rejoin ${native:+-DRESUME} "$src/host/entry.S" "$src/host/digest.c" "$src/retirecpu/core/kernel.c"
ld --gc-sections -m elf_i386 -z noexecstack --defsym=origin=0x12000000 \
   -T "$src/host/kernel.ld" -o ../core.elf entry.o kernel.o digest.o wire.o task.o $native
objcopy -O binary ../core.elf ../core.bin
