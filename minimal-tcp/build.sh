#!/bin/sh
# Build and audit the freestanding codec objects for the disposable i386 VM.
set -eu
dir=${1:?new output directory}
mkdir "$dir"
for mode in compact deny_queue deny_cursor; do
    obj="$dir/$mode.o"
    rustc --edition=2021 --target i686-unknown-linux-gnu --crate-type=lib \
        --emit=obj -O -C panic=abort -C relocation-model=static \
        -C no-vectorize-loops -C no-vectorize-slp --cfg "$mode" \
        minimal-tcp/guest.rs -o "$obj"
    nm -u "$obj"
    test -z "$(nm -u "$obj")"
    if objdump -d "$obj" | grep -E '%(xmm|ymm|zmm|mm)[0-9]'; then exit 1; fi
    sha256sum "$obj"
done
