#!/bin/sh
# Build only ordinary files, never mount or pivot anything on the build host.
set -eu
out=${1:?private empty build directory}
bb=${BUSYBOX:?static busybox}
r="$out/initrd-tree"
mkdir -p "$r/bin" "$r/stage" "$r/dev" "$r/proc"
cp "$bb" "$r/bin/busybox"
for phase in a b; do
    dest="$r/$phase"
    mkdir -p "$dest"/bin "$dest"/sbin "$dest"/dev "$dest"/proc "$dest"/run "$dest"/etc
    printf 'ID=theseus-%s\n' "$phase" >"$dest/etc/os-release"
    gcc -std=c11 -Wall -Wextra -Werror -Os -static -s -DPHASE_"$phase" \
        userspace/init.c -o "$dest/sbin/init"
done
mkdir "$r/a/next" "$r/b/retired"
cp "$bb" "$r/a/bin/"
ln -s busybox "$r/a/bin/sh"
ln -s busybox "$r/a/bin/uname"
cp /bin/dash /usr/bin/uname "$r/b/bin/"
ln -s dash "$r/b/bin/sh"
mkdir -p "$r/b/lib64" "$r/b/lib/x86_64-linux-gnu"
cp -L /lib64/ld-linux-x86-64.so.2 "$r/b/lib64/"
cp -L /lib/x86_64-linux-gnu/libc.so.6 "$r/b/lib/x86_64-linux-gnu/"
CGO_ENABLED=0 GOARCH=amd64 GOOS=linux go build -buildvcs=false -ldflags='-s -w' -o "$r/worker" ./userspace/worker
cp userspace/boot.sh "$r/init"
chmod 755 "$r/init"
(cd "$r" && find . -print | "$bb" cpio -o -H newc) >"$out/initrd"
