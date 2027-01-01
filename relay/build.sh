#!/bin/sh
# From the repository root. All images live in the caller's new directory.
set -eu
out=${1:?new build directory}
mkdir "$out"
out=$(cd "$out" && pwd)
cp -r exchange equivalence "$out/"
cp relay/guest.rs "$out/exchange/"
# Use the real boot, memory, paging, serial, and computation machinery.
sed -i '/^mod model;/a mod guest;
 /let page = memory();/a\    guest::run();
' "$out/exchange/kernel.rs"
sed 's/ORIGIN_ADDR/0x200000/g' exchange/core.ld > "$out/core.ld"
rustc --target i686-unknown-linux-gnu --edition=2021 -C panic=abort \
  -C relocation-model=static -C overflow-checks=yes -O -C linker=rust-lld \
  -C link-arg="-T$out/core.ld" -A unreachable_code -A unused_variables \
  "$out/exchange/kernel.rs" -o "$out/theseus.elf"
gcc -Wall -Wextra -Werror -O2 -static relay/init.c -o "$out/init"
cd "$out"
# Ubuntu 24.04's signed generic kernel package, unpacked without installation.
pkg=$(apt-cache depends linux-image-virtual | awk '/Depends: linux-image-[0-9]/{print $2;exit}')
test -n "$pkg"
apt-get download "$pkg"
dpkg-deb -x ./*.deb unpack
cp unpack/boot/vmlinuz-* vmlinuz
printf 'init\n' | cpio --quiet -o -H newc --owner=0:0 >initrd
sha256sum theseus.elf vmlinuz initrd
