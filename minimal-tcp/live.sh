#!/bin/sh
# From repository root. Use copies so the stock harness is still reproducible.
set -eu
objects=$(realpath "${1:?codec directory}")
dest=${2:?new result directory}
mkdir "$dest"
dest=$(realpath "$dest")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 1' HUP INT TERM
cp -r host capstone relay flight native runtime witness stock stock_cases.py "$work/"
cd "$work"
# Bind the Rust entry points in place of exactly two 460-byte copy loops.
sed -i '
s/u8 wire\[sizeof(struct handoff)\];/u8 wire[338];/
 /extern void invalid_opcode/i\
_Static_assert(sizeof(struct handoff)==460,"ABI size");\
extern unsigned tcp_encode(const void *,void *,unsigned);\
extern unsigned tcp_decode(const void *,void *,unsigned);
 /for(unsigned i=0;i<sizeof(\*h);i++)/d
 /((u8 \*)h)\[i\]=m->wire/c\
    if(!tcp_decode(m->wire,h,1-ROLE)) reject(253);
 /m->wire\[ROLE .*\]=((u8 \*)h)/c\
        if(!tcp_encode(h,m->wire,ROLE)) stop("fail encoding");
' capstone/transfer.h
grep -F 'wire[338]' capstone/transfer.h
grep -F 'if(!tcp_encode(' capstone/transfer.h
grep -F 'if(!tcp_decode(' capstone/transfer.h
sed -i 's/entry.o kernel.o digest.o wire.o$/& "$CODEC"/' host/build.sh
grep -F '"$CODEC"' host/build.sh
export CODEC="$objects/compact.o"
python3 -u -m capstone.run --save "$dest/live"
python3 -u -m capstone.run --payload --save "$dest/payload"
for mode in deny_queue deny_cursor; do
    export CODEC="$objects/$mode.o"
    if python3 -u -m capstone.run --save "$dest/$mode" >"$dest/$mode.log" 2>&1; then
        echo "Unexpected success in $mode" >&2
        exit 1
    fi
    cat "$dest/$mode.log"
    grep -q 'adopt 1 owner 4280320 attempt 1' "$dest/$mode.log"
    grep -q 'fail handoff seal' "$dest/$mode.log"
done
