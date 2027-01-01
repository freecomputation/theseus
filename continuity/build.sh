#!/bin/sh
# Use the existing relay build in a disposable tree, leaving its sources intact.
set -eu
out=${1:?absolute new output directory}
case "$out" in /*) ;; *) exit 2;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r exchange equivalence "$tmp/"
mkdir "$tmp/relay"
cp continuity/init.c continuity/guest.rs "$tmp/relay/"
python3 continuity/emit.py "$tmp/generated" continuity/ring.json continuity/shift.json continuity/path4.json continuity/path5.json continuity/signed.json
cp "$tmp/generated/tables.rs" "$tmp/exchange/"
cp "$tmp/generated/tables.h" "$tmp/relay/"
script=$PWD/relay/build.sh
(cd "$tmp" && sh "$script" "$out")
cp "$tmp/generated/replies.json" "$out/"
