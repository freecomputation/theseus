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
(
    cd minimal-tcp/results
    sha256sum -c SHA256SUMS
    for log in deny_queue.log deny_cursor.log; do
        grep -q 'adopt 1 owner 4280320 attempt 1' "$log"
        grep -q 'fail handoff seal' "$log"
    done
)
for path in capstone/results capstone/repeat capstone/payload minimal-tcp/results/live minimal-tcp/results/payload "$@"; do
    if test "${path##*/}" = payload; then
        python3 -m capstone.verify --payload "$path"
    else
        python3 -m capstone.verify "$path"
    fi
    "$tmp/frames" "$path" > "$tmp/input"
    "$tmp/replay" < "$tmp/input"
done
