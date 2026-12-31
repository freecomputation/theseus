#!/bin/sh
set -eu
d=$1
cfg=vm/select.cfg
tags=
if [ "${2:-}" = relay ]; then
 cfg=relay/auto.cfg
 tags=relay
elif [ "${2:-}" = warm ]; then
 tags=relay
fi
GOARCH=amd64 GOOS=linux CGO_ENABLED=0 go build -tags "$tags" -buildvcs=false -ldflags "-X main.disk=/dev/vda" -o "$d/linux/bridge" ./vm
xz -dc "$MODULES/kernel/drivers/block/virtio_blk.ko.xz" >"$d/linux/virtio_blk.ko"
sed -i "/^busybox uname/i busybox insmod /virtio_blk.ko || exit 1" "$d/linux/init"
(cd "$d/linux" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/initrd"
mkdir "$d/cd"
cp "$KERNEL" "$d/cd/linux"
cp "$NETBSD_KERNEL" "$d/cd/netbsd"
cp "$d/initrd" "$d/cd/"
cp "$cfg" "$d/cd/select.cfg"
echo "normal (cd)/select.cfg" > "$d/early.cfg"
grub-script-check "$cfg"
grub-mkimage -O i386-pc-eltorito -d "${GRUB_DIR:-/usr/lib/grub/i386-pc}" \
    -c "$d/early.cfg" -p '(cd)/grub' -o "$d/cd/grub.img" \
    biosdisk iso9660 bsd linux normal echo serial terminal boot read test loadenv halt
xorriso -as mkisofs -o "$d/boot.iso" -b grub.img -no-emul-boot \
    -boot-load-size 4 -boot-info-table "$d/cd"
