#!/bin/sh
# Run from repository root on Linux x86_64 with Rust's i686 Linux target.
set -eu
out=${1:?choose an empty output directory}
mkdir -p "$out"
out=$(cd "$out" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
qemu=${QEMU:-qemu-system-x86_64}
"$qemu" --version
rustc --version
# Use the established AP vector at 0x9000 directly, bypassing Linux.
# Both processor paths jump to one Rust image with separate stacks.
sed -e 's/0x608,/0x609,/' -e 's/0x12000000,/repeat_entry,/' rejoin/boot.S > "$tmp/start.S"
test "$(grep -c 'repeat_entry,' "$tmp/start.S")" = 2
grep -q '0x609,' "$tmp/start.S"
as --32 "$tmp/start.S" -o "$tmp/start.o"
for mode in alternate missing delayed race; do
    trace="$out/$mode.log"
    test ! -e "$trace" || { echo "refusing to replace $trace" >&2; exit 1; }
    REPEAT_MODE="$mode" rustc --target i686-unknown-linux-gnu --edition=2021 \
        -C panic=abort -C relocation-model=static -C overflow-checks=yes -O \
        -C linker=rust-lld -C link-arg=-Trepeat/guest.ld -C link-arg="$tmp/start.o" \
        --cfg "$mode" repeat/guest.rs -o "$tmp/$mode.elf"
    status=0
    timeout 45 "$qemu" -machine pc -accel tcg,thread=multi -cpu max \
        -smp 2,sockets=1,cores=2,threads=1 -m 320M -display none -serial none \
        -monitor none -no-reboot -nic none -kernel "$tmp/$mode.elf" \
        -debugcon "file:$trace" -global isa-debugcon.iobase=0xe9 \
        -device isa-debug-exit,iobase=0xf4,iosize=4 || status=$?
    echo "begin $mode $status"
    cat "$trace"
    echo "end $mode"
    test "$status" = 33
    test "$(grep -c '^slice ' "$trace")" = 100
    grep -q '^pass .* 4003 6 1 0 1 500500 207088$' "$trace"
done
go run repeat/verify.go "$out"
