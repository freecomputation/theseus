#!/bin/sh
# From repository root on Linux x86_64. Only creates private scratch disks.
set -eu
out=${1:?choose a new CSV file}
test ! -e "$out" || { echo "refusing to replace $out" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 1' HUP INT TERM
qemu=${QEMU:-qemu-system-x86_64}
"$qemu" --version
rustc --version
go version
rustc --edition=2021 -C overflow-checks=yes -D warnings -O --test exchange/ready.rs -o "$tmp/ready"
"$tmp/ready"
for name in a b ab ba shortab shortba fault wrongword wrongcursor diskab diskba flip spoiled packab packba oneflip limited fitab fitba edgeab edgeba spanab spanba ringab ringba dirty shieldab shieldba mendab mendba hole far alias; do
    set --
    case $name in
        b|ba|shortba|diskba|packba|fitba|edgeba|spanba|ringba|oneflip|shieldba|mendba) base=0x400000; limit=0x410000; set -- --cfg beta ;;
        *) base=0x200000; limit=0x210000 ;;
    esac
    case $name in
        a|b) set -- "$@" --cfg steady ;;
        wrong*) set -- "$@" --cfg compact --cfg "$name" ;;
        short*) set -- "$@" --cfg compact ;;
        fit*|edge*|span*) set -- "$@" --cfg residual --cfg dense --cfg "${name%??}" ;;
        shield*) set -- "$@" --cfg shield ;;
        mend*) set -- "$@" --cfg shield --cfg mend ;;
        hole|far|alias) set -- "$@" --cfg shield --cfg "$name" ;;
        ring*) set -- "$@" --cfg residual --cfg dense --cfg recycle ;;
        dirty) set -- "$@" --cfg residual --cfg dense --cfg recycle --cfg dirty ;;
        pack*) set -- "$@" --cfg residual --cfg dense ;;
        oneflip|limited) set -- "$@" --cfg residual --cfg dense --cfg "$name" ;;
        disk*) set -- "$@" --cfg residual ;;
        flip|spoiled) set -- "$@" --cfg residual --cfg "$name" ;;
        fault) set -- "$@" --cfg fault ;;
    esac
    sed "s/ORIGIN_ADDR/$base/g" exchange/core.ld > "$tmp/core.ld"
    rustc --target i686-unknown-linux-gnu --edition=2021 \
        -C panic=abort -C relocation-model=static -C overflow-checks=yes -O \
        -C linker=rust-lld -C link-arg="-T$tmp/core.ld" "$@" \
        exchange/kernel.rs -o "$tmp/$name.elf"
    objcopy -O binary --gap-fill=0 --pad-to="$limit" "$tmp/$name.elf" "$tmp/$name.bin"
    test "$(wc -c < "$tmp/$name.bin")" = 65536
    (cd "$tmp" && sha256sum "$name.bin")
done
go run exchange/verify.go "$qemu" "$tmp" "$out"
