#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -u test44.py --all
python3 -u test45.py
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for item in ring shift path4 path5 signed; do
    python3 compile44.py "$item.json" > "$tmp/cert"
    python3 check.py "$item.json" "$tmp/cert"
    python3 chain.py "$item.json" "$tmp/cert" > "$tmp/chain"
    cmp "$tmp/cert" "examples/$item.cert.json"
    cmp "$tmp/chain" "examples/$item.chain.json"
done
python3 compile44.py ring.json --refute examples/bad.json > "$tmp/refutation"
cmp "$tmp/refutation" examples/refutation.json
