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
for name in a b ab ba shortab shortba fault wrongword wrongcursor diskab diskba flip spoiled packab packba oneflip limited fitab fitba edgeab edgeba spanab spanba ringab ringba dirty shieldab shieldba mendab mendba hole far alias \
    wideab wideba healab healba phaseab phaseba phaseab2 phaseba2 pairab pairba pairab2 pairba2 \
    wdouble wmixed wpadding pdouble pmixed \
    sideab sideba sideab2 sideba2 fixab fixba fixab2 fixba2 \
    skewab skewba skewab2 skewba2 sdouble joint jointpar \
    bareab bareba bareab2 bareba2 blindab blindba blindab2 blindba2 \
    guardab guardba guardab2 guardba2 guardfixab guardfixba guardfixab2 guardfixba2 \
    guardbadab guardbadba guardbadab2 guardbadba2 guardbothab guardbothba guardbothab2 guardbothba2 \
    collision guarddouble guardmixed guardpad \
    lazyguardbadab lazyguardbadba lazyguardbadab2 lazyguardbadba2 \
    lazyguardbothab lazyguardbothba lazyguardbothab2 lazyguardbothba2 \
    lazyguarddouble lazyguardmixed; do
    set --
    profile=${name#lazy}
    case $profile in
        b|ba|shortba|diskba|packba|fitba|edgeba|spanba|ringba|oneflip|shieldba|mendba|wideba|healba|phaseba|phaseba2|pairba|pairba2|sideba|sideba2|fixba|fixba2|skewba|skewba2|bareba*|blindba*|guard*ba|guard*ba2) base=0x400000; limit=0x410000; set -- --cfg beta ;;
        *) base=0x200000; limit=0x210000 ;;
    esac
    case $profile in
        a|b) set -- "$@" --cfg steady ;;
        wrong*) set -- "$@" --cfg compact --cfg "$name" ;;
        short*) set -- "$@" --cfg compact ;;
        fit*|edge*|span*) set -- "$@" --cfg residual --cfg dense --cfg "${name%??}" ;;
        bare*) set -- "$@" --cfg shield --cfg bare ;;
        blind*) set -- "$@" --cfg shield --cfg bare --cfg mend ;;
        collision) set -- "$@" --cfg shield --cfg bare --cfg cross ;;
        guarddouble) set -- "$@" --cfg shield --cfg guard --cfg cross --cfg start_b ;;
        guardmixed) set -- "$@" --cfg shield --cfg guard --cfg mixed --cfg start_b ;;
        guardpad) set -- "$@" --cfg shield --cfg guard --cfg padding --cfg start_b ;;
        guardfix*|guardboth*) set -- "$@" --cfg shield --cfg guard --cfg mend ;;
        guard*) set -- "$@" --cfg shield --cfg guard ;;
        side*|skew*) set -- "$@" --cfg shield --cfg side ;;
        fix*) set -- "$@" --cfg shield --cfg side --cfg mend ;;
        sdouble) set -- "$@" --cfg shield --cfg side --cfg alias ;;
        joint|jointpar) set -- "$@" --cfg shield --cfg side --cfg start_b --cfg "$name" ;;
        wide*) set -- "$@" --cfg shield --cfg wide ;;
        heal*) set -- "$@" --cfg shield --cfg wide --cfg mend ;;
        phase*) set -- "$@" --cfg shield --cfg phase ;;
        pair*) set -- "$@" --cfg shield --cfg phase --cfg mend ;;
        wdouble) set -- "$@" --cfg shield --cfg wide --cfg alias ;;
        pdouble) set -- "$@" --cfg shield --cfg phase --cfg alias ;;
        wmixed) set -- "$@" --cfg shield --cfg wide --cfg mixed ;;
        pmixed) set -- "$@" --cfg shield --cfg phase --cfg mixed ;;
        wpadding) set -- "$@" --cfg shield --cfg wide --cfg padding ;;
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
    case $profile in
        # skew, blind, guardbad and guardboth invert the configured starter.
        phase*2|pair*2|side*2|fix*2|skewab|skewba|bare*2|blindab|blindba|guardab2|guardba2|guardfix*2|guardbadab|guardbadba|guardbothab|guardbothba) set -- "$@" --cfg start_b ;;
    esac
    if [ "$profile" != "$name" ]; then set -- "$@" --cfg lazy; fi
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
