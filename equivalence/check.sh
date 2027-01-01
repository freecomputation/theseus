#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
rustc --version
lean --version
rustfmt --edition 2021 --check check.rs
for mode in debug release; do
    level=0
    if [ "$mode" = release ]; then level=3; fi
    rustc --edition=2021 -D warnings -C overflow-checks=yes -C opt-level="$level" check.rs -o "$tmp/check"
    "$tmp/check" > "$tmp/$mode"
    cat "$tmp/$mode"
    diff -u results.txt "$tmp/$mode"
done
for proof in Simulation Private; do
    lean -DwarningAsError=true "$proof.lean" > "$tmp/$proof" || { cat "$tmp/$proof"; exit 1; }
    cat "$tmp/$proof"
    if grep -q 'sorryAx' "$tmp/$proof"; then exit 1; fi
done
