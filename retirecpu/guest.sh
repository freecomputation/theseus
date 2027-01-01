#!/bin/sh
# Assemble a private initramfs. The test harness supplies the input files.
set -eu
d=$(cd "${1:?private build directory}" && pwd)
root="$d/linux"
mkdir "$root"
mkdir "$root"/bin "$root"/dev "$root"/proc "$root"/sys "$root"/tmp
cp "$d/nonce" "$d/program" "$root/"
if [ -f "$d/chunk" ]; then
    # Reuse the pinned preemption profile, in a private build directory.
    tool="$d/linux-build"
    mkdir "$tool"
    for dir in preempt stock runtime; do ln -s "$PWD/$dir" "$tool/$dir"; done
    (cd "$tool" && sh preempt/build.sh)
    cp "$tool/build/preempt/linux" "$root/runtime"
    cp "$BASE/usr/bin/cksum" "$d/chunk" "$root/"
fi
if [ -f "$d/tcp" ]; then touch "$root/tcp"; fi
if [ -f "$d/reject" ]; then touch "$root/reject"; fi
if [ -f "$d/autonomous" ]; then cp "$d/autonomous" "$root/autonomous"; fi
cp "$BUSYBOX" "$root/bin/busybox"
GOOS=linux GOARCH=amd64 CGO_ENABLED=0 go build -buildvcs=false -ldflags="-s -w" -o "$root/guest" ./retirecpu/guest
cat >"$root/init" <<'INIT'
#!/bin/busybox sh
set -e
export PATH=/bin THESEUS_RETIRECPU=disposable
busybox mount -t devtmpfs devtmpfs /dev
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
exec /guest </dev/console >/dev/console 2>&1
INIT
chmod 755 "$root/init"
(cd "$root" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/initrd"
