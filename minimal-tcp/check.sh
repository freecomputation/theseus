#!/bin/sh
# Run from the repository root. No guest or network required for replay.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
rustc --edition 2021 --test -D warnings minimal-tcp/replay.rs -o "$tmp/tests"
"$tmp/tests" --test-threads=1
rustc --edition 2021 -O -D warnings -C overflow-checks=yes minimal-tcp/replay.rs -o "$tmp/replay"
go build -o "$tmp/frames" minimal-tcp/frames.go
for path in capstone/results capstone/repeat capstone/payload "$@"; do
    if test "$path" = capstone/payload; then
        python3 -m capstone.verify --payload "$path"
    else
        python3 -m capstone.verify "$path"
    fi
    "$tmp/frames" "$path" > "$tmp/input"
    "$tmp/replay" < "$tmp/input"
done
