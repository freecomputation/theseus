#!/bin/sh
# Run from the theseus repository root with the pinned theseus-csm next to it.
set -eu
root=$(pwd)
csm=$(cd ../theseus-csm && pwd)
test "$(git -C "$csm" rev-parse HEAD)" = fcd319578a068da66b57a42c2ddef87a1318efef
git -C "$csm" diff --exit-code HEAD -- block cmd/block-driver go.mod >&2
tmp=$(mktemp -d)
tmp=$(cd "$tmp" && pwd)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
export CGO_ENABLED=0 GOWORK=off GOPROXY=off
(
    cd "$csm"
    for v in v1 v2; do
        go build -buildvcs=false -ldflags "-X main.version=$v" -o "$tmp/driver-$v" ./cmd/block-driver
    done
    go build -buildvcs=false -o "$tmp/bridge" "$root/pending/bridge.go"
    go vet "$root/pending/bridge.go"
)
cd "$root"
rustc --edition=2021 -D warnings -C overflow-checks=yes -O --test recovery/record.rs -o "$tmp/check"
"$tmp/check" >&2
rustc --edition=2021 -D warnings -C overflow-checks=yes -O recovery/trial.rs -o "$tmp/trial"
cd "$tmp"
./trial test || { cat writes >&2; exit 1; }
