#!/bin/sh
# Only for use inside an ephemeral Debian 13 amd64 container.
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
apt-get -qq install -y --no-install-recommends busybox-static binutils gcc golang-go python3 qemu-system-x86 xz-utils >/dev/null
cd /tmp
kernel=$(apt-cache depends linux-image-cloud-amd64 | awk '$1=="Depends:" && $2 ~ /^linux-image-/ {print $2; exit}')
test -n "$kernel"
apt-get download "$kernel"
dpkg-deb -x "$kernel"*.deb /tmp/linux
export KERNEL=$(echo /tmp/linux/boot/vmlinuz-*)
export MODULES=$(echo /tmp/linux/usr/lib/modules/*)
export BUSYBOX=$(command -v busybox)
test -f "$KERNEL"
test -f "$MODULES/kernel/drivers/net/tun.ko.xz"
echo "$KERNEL" "$MODULES" "$BUSYBOX"
qemu-system-x86_64 --version
go version
gcc --version | head -1
cd /src
export ZLIB=/tmp/zlib-1.3.1
tar xzf /zlib.tgz -C /tmp
(cd "$ZLIB" && sha256sum -c /src/runtime/sources.sha256 --quiet)
sh minimal-tcp/live.sh /objects /capture/run
