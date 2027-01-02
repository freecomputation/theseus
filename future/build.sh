#!/bin/sh
# Reuse the exchange boot path with a private copy of both guest sources.
set -eu
out=${1:?new absolute build path required}
case "$out" in /*) ;; *) exit 2;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r exchange equivalence "$tmp/"
mkdir "$tmp/relay"
cp future/init.c future/guest.rs "$tmp/relay/"
script=$PWD/relay/build.sh
(cd "$tmp" && sh "$script" "$out")
