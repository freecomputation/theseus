#!/bin/sh
set -eu
d=$1
# Reuse the paired VM filesystem layout, drivers, ccm CLI and console.
(cd ../theseus-csm/integration && sh bridge/build.sh "$d")
for os in linux netbsd; do
 GOARCH=amd64 GOOS="$os" CGO_ENABLED=0 go build -buildvcs=false -o "$d/$os/bridge" ./vm
 if [ "${2:-}" = stock ]; then
  mkdir -p "$d/$os/usr/bin"
  for app in wc cksum; do
   cp "$BASE/usr/bin/$app" "$d/$os/usr/bin/$app"
   cp "build/$app/$os" "$d/$os/runtime-$app"
  done
  (cd "$d/$os/usr/bin" && sha256sum -c "$OLDPWD/stock/fixtures.sha256")
 else
  cp "build/app-$os" "$d/$os/app"
 fi
done
if [ "${2:-}" = stock ]; then
 ln -s /libexec "$d/netbsd/usr/libexec"
 ln -s /lib "$d/netbsd/usr/lib"
fi
(cd "$d/linux" && find . -print | "$BUSYBOX" cpio -o -H newc) >"$d/initrd"
rm "$d/root.img"
"$MAKEFS" -t ffs -B little -F "$d/spec" -o version=1 -s 64m "$d/root.img" "$d/netbsd"
