#!/bin/busybox sh
# Private initramfs only. No external block devices or network interfaces.
set -eu
[ "$$" = 1 ] && [ "${THESEUS_LAB:-}" = roots ] || exit 1
b=/bin/busybox
$b mount -t proc proc /proc
$b grep -qw theseus.disposable=1 /proc/cmdline || exit 1
$b umount /proc
$b mount -t tmpfs phase-a /stage
$b cp -a /a/. /stage/
$b mount -t tmpfs phase-b /stage/next
$b cp -a /b/. /stage/next/
$b mount -t devtmpfs devtmpfs /stage/dev
$b mount -t proc proc /stage/proc
$b mount -t tmpfs keep /stage/run
$b cp /worker /stage/run/worker
$b ip link set lo up
exec "$b" switch_root /stage /sbin/init
