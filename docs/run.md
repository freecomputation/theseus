# reproduce the experiment

use a linux amd64 build host with gcc, gnu binutils, coreutils, make,
python 3.10 or newer with zlib, and go 1.23 or newer. use a clean
working directory. keep all three freecomputation repositories side by
side. the go module uses relative replacements.

```sh
git clone https://github.com/freecomputation/theseus.git
git clone https://github.com/freecomputation/theseus-ccm.git
git clone https://github.com/freecomputation/theseus-csm.git
git -C theseus-ccm checkout 2dc33dcafc5490cfc5d97103c14cbfd59b27dddc
git -C theseus-csm checkout fcd319578a068da66b57a42c2ddef87a1318efef
git clone --depth 1 --branch v1.3.1 https://github.com/madler/zlib.git
export ZLIB="$PWD/zlib"
cd theseus
make test
```

use the unconfigured zlib checkout. the build checks the
[upstream source hashes](../runtime/sources.sha256), compiles one
application object and links two guest images with local syscall
adapters. the host reference uses a separate normal libc build.
`make test` runs local stream tests plus go tests and vet checks.

## vm inputs

follow the [paired guest setup](https://github.com/freecomputation/theseus-csm/blob/fcd319578a068da66b57a42c2ddef87a1318efef/integration/bridge/README.md#run)
and [netbsd serial boot instructions](https://github.com/freecomputation/theseus-csm/blob/fcd319578a068da66b57a42c2ddef87a1318efef/README.md#netbsd-amd64).
use trusted local inputs and absolute paths. no network is needed
by either guest.

```sh
export QEMU=/path/to/qemu-system-x86_64
export KERNEL=/path/to/linux-amd64-bzImage
export BUSYBOX=/path/to/static-busybox
export BASE=/path/to/extracted-netbsd-amd64-base
export BOOT_ISO=/path/to/netbsd-serial-sd0a.iso
export MAKEFS=/path/to/nbmakefs
make vm
```

this repeats the local checks before booting three guest pairs in
sequence. each guest has 512 mib ram. the controller creates the shared
8 mib nvme image under a temporary directory. the netbsd root is a
private ffs image and the linux root is an initramfs. keep
`CSM_BRIDGE` unset on the host. never attach a real disk or run the
guest agent outside the disposable test machines.
