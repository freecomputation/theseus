#!/bin/sh
# Build the independent Linux peer. Never change the build host's networking.
set -eu
d=${1:?private build directory}
root=$d/witness
mkdir "$root"
mkdir "$root"/bin "$root"/dev "$root"/proc "$root"/sys "$root"/tmp
cp "$BUSYBOX" "$root/bin/busybox"
xz -dc "$MODULES/kernel/drivers/net/tun.ko.xz" >"$root/tun.ko"
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -ldflags="-s -w" -o "$root/peer" "${WITNESS_SRC:-./witness}"
cat >"$root/init" <<'INIT'
#!/bin/busybox sh
set -e
export PATH=/bin
busybox mount -t devtmpfs devtmpfs /dev
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
busybox insmod /tun.ko
busybox stty -F /dev/ttyS1 115200 raw -echo -ixon -ixoff -crtscts clocal
# Allow long guest preparation without a second connect attempt.
echo 10 >/proc/sys/net/ipv4/tcp_syn_retries
export THESEUS_WITNESS=isolated
exec /peer </dev/console >/dev/console 2>&1
INIT
chmod 755 "$root/init"
(cd "$root" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/witness-initrd"
