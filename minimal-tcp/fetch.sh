#!/bin/sh
# Fetch the release tarball only. Verify before extraction and again by
# individual source files in the container.
set -eu
dest=${1:?new path for zlib-1.3.1.tar.gz}
test ! -e "$dest"
sha=9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
for base in https://github.com/madler/zlib/releases/download/v1.3.1 https://zlib.net/fossils; do
    if curl -fsSL --retry 3 "$base/zlib-1.3.1.tar.gz" -o "$tmp" &&
       echo "$sha  $tmp" | sha256sum -c -; then
        cp "$tmp" "$dest"
        exit 0
    fi
    echo "Could not verify release from $base" >&2
done
exit 1
