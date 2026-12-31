#!/bin/sh
set -eu
d=$1
src=$(pwd)
(
cd "$d"
cc32() {
    gcc -m32 -DBASE=0x6000000 -ffreestanding -fno-stack-protector -fno-pie \
        -fno-builtin -O2 -Wall -Wextra -Werror -mno-sse -mno-mmx \
        -I"$src/host" -c "$@"
}
cc32 -DCCM "$src/host/tasks.S"
objcopy -j .text -O binary tasks.o task.bin
test "$(wc -c <task.bin)" -le 4096
# entry.S carries an unused root image. The bridge needs only the task ABI.
dd if=/dev/zero of=beta.root bs=4096 count=1 2>/dev/null
wire=
flags=
if [ -f linux/tcp ]; then
    cc32 -DBRIDGE "$src/host/wire.c"
    wire=wire.o
    flags=-DBRIDGE
fi
cc32 $flags "$src/host/entry.S" "$src/host/digest.c" "$src/bridge/core/start.S" "$src/bridge/core/kernel.c"
ld --gc-sections -m elf_i386 -z noexecstack -T "$src/bridge/core/kernel.ld" \
    -o theseus.elf start.o entry.o kernel.o digest.o $wire
objcopy -O binary theseus.elf linux/theseus.bin
)
if [ -f "$d/linux/chunk" ]; then
    # Reuse the stock profile without writing to the caller's build tree.
    for dir in preempt stock runtime; do ln -s "$src/$dir" "$d/$dir"; done
    (cd "$d" && sh preempt/build.sh)
fi
export GOARCH=amd64 CGO_ENABLED=0
for GOOS in linux netbsd; do
    export GOOS
    root=$d/$GOOS
    mkdir -p "$root/bin" "$root/sbin" "$root/dev" "$root/etc" "$root/tmp" "$root/var/run" "$root/proc" "$root/sys"
    if [ -f "$d/linux/chunk" ]; then
        cp "$d/build/preempt/$GOOS" "$root/runtime"
        cp "$BASE/usr/bin/cksum" "$root/cksum"
    fi
    if [ -f "$d/linux/tcp" ]; then touch "$root/tcp"; fi
    cp "$d/program" "$d/nonce" "$root/"
    go build -buildvcs=false -ldflags="-s -w" -o "$root/bridge" ./bridge
done
cp "$BUSYBOX" "$d/linux/bin/busybox"
cat >"$d/linux/init" <<'INIT'
#!/bin/busybox sh
set -e
export PATH=/bin THESEUS_BRIDGE=disposable
busybox mount -t devtmpfs devtmpfs /dev
busybox mount -t proc proc /proc
exec /bridge </dev/console >/dev/console 2>&1
INIT
chmod 755 "$d/linux/init"
(cd "$d/linux" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/initrd"
cp -a "$BASE/lib" "$BASE/libexec" "$root/"
cp "$BASE/bin/sh" "$root/bin/"
for file in init mount mount_tmpfs halt; do cp "$BASE/sbin/$file" "$root/sbin/"; done
cat >"$root/etc/rc" <<'RC'
#!/bin/sh
export PATH=/bin:/sbin THESEUS_BRIDGE=disposable
mount -t tmpfs tmpfs /tmp
exec /bridge </dev/console >/dev/console 2>&1
RC
chmod 755 "$root/etc/rc"
cat >"$d/spec" <<'SPEC'
. type=dir uid=0 gid=0 mode=0755
./dev type=dir uid=0 gid=0 mode=0755
./dev/console type=char device=netbsd,0,0 mode=600 gid=0 uid=0
./dev/null type=char device=netbsd,2,2 mode=666 gid=0 uid=0
./dev/zero type=char device=netbsd,2,12 mode=666 gid=0 uid=0
./dev/random type=char device=netbsd,46,0 mode=444 gid=0 uid=0
./dev/urandom type=char device=netbsd,46,1 mode=644 gid=0 uid=0
./dev/tty type=char device=netbsd,1,0 mode=600 gid=0 uid=0
./dev/rwd0d type=char device=netbsd,3,3 mode=400 gid=0 uid=0
SPEC
if [ -f "$d/linux/tcp" ]; then
    echo './dev/dty00 type=char device=netbsd,8,524288 mode=600 gid=0 uid=0' >>"$d/spec"
fi
"$MAKEFS" -t ffs -B little -F "$d/spec" -o version=1 -s 64m "$d/root.img" "$root"
