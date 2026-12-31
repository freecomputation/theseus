#!/bin/sh
set -eu
src=$(pwd)/host
d=$1
opts=
if [ "${EXPERIMENT:-0}" = 1 ]; then
    opts="-DEXPERIMENT"
    if [ "${INJECT:-0}" = 1 ]; then opts="$opts -DINJECT"; fi
fi
if [ "${NATIVE:-0}" = 1 ]; then
    test "${EXPERIMENT:-0}" = 1
    sh native/build.sh "$d"
    opts="$opts -DNATIVE"
    if [ "${PAYLOAD:-0}" = 1 ]; then opts="$opts -DPAYLOAD"; fi
fi
wire="$src/wire.c"
peer=witness/build.sh
if [ "${FLIGHT:-0}" = 1 ]; then
    opts="$opts -DFLIGHT"
    wire="$src/../flight/wire.c"
    peer=flight/build.sh
fi
if [ "${STANDALONE:-0}" = 1 ]; then
    test "${FLIGHT:-0}" = 0
    test "${NATIVE:-0}" = 1
    opts="$opts -DSTANDALONE"
fi
(
cd "$d"
cc32() {
    gcc $opts -m32 -ffreestanding -fno-stack-protector -fno-pie -fno-builtin \
        -O2 -Wall -Wextra -Werror -mno-sse -mno-mmx -c "$@"
}
if [ "${STANDALONE:-0}" = 1 ]; then
    cc32 "$src/digest.c"
    cc32 -x c /dev/null -o wire.o
else
    cc32 "$src/digest.c" "$wire"
fi
for name in alpha beta; do
    if [ "$name" = alpha ]; then role=0; else role=1; fi
    cc32 -DROLE="$role" "$src/init.S" -o "$name-init.o"
    objcopy -j .text -O binary "$name-init.o" "$name-init.bin"
done
python3 "$src/root.py"
for name in alpha beta; do
    if [ "$name" = alpha ]; then base=0x200000; else base=0x400000; fi
    cc32 -DBASE="$base" -DHOLD="${HOLD:-40}" "$src/kernel.c" "$src/entry.S"
    ld -m elf_i386 -z noexecstack --defsym=origin="$base" -T "$src/kernel.ld" \
        -o "$name.elf" entry.o kernel.o digest.o wire.o
    objcopy -O binary "$name.elf" "$name.bin"
done
cc32 -DCCM "$src/tasks.S" -o machine.o
cc32 "$src/tasks.S" -o stream.o
for i in machine stream; do
    objcopy -j .text -O binary "$i.o" "$i.bin"
    test "$(wc -c <"$i.bin")" -le 4096
done
python3 - <<'PY'
from pathlib import Path
from hashlib import sha256
with open("manifest","wb") as f:
    for name in ["alpha","beta"]:
        src = Path(name+".bin").read_bytes()
        if len(src)>65536:
            raise ValueError(name)
        h = sha256(src.ljust(65536,b"\0"))
        print(name,h.hexdigest())
        f.write(h.digest())
PY
cc32 "$src/boot.S"
ld -m elf_i386 -T "$src/boot.ld" -o host.elf boot.o
)
if [ "${STANDALONE:-0}" = 0 ]; then sh "$peer" "$d"; fi
