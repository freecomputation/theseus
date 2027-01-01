#!/bin/sh
# From the repository root, test the gate and verify archived guest traces.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
rustc --edition=2021 -D warnings -O -C overflow-checks=yes --test repeat/owner.rs -o "$tmp/owner"
"$tmp/owner" --test-threads=1 --nocapture
go run repeat/verify.go repeat/results
go run repeat/verify.go repeat/replicate
