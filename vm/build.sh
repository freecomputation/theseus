#!/bin/sh
set -eu
d=$1
# Reuse the paired VM filesystem layout, drivers, ccm CLI and console.
(cd ../theseus-csm/integration && sh bridge/build.sh "$d")
for os in linux netbsd; do
 GOARCH=amd64 GOOS="$os" CGO_ENABLED=0 go build -buildvcs=false -o "$d/$os/bridge" ./vm
 cp "build/app-$os" "$d/$os/app"
done
(cd "$d/linux" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/initrd"
rm "$d/root.img"
"$MAKEFS" -t ffs -B little -F "$d/spec" -o version=1 -s 64m "$d/root.img" "$d/netbsd"
