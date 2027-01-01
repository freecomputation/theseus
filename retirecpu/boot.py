"""Prepare boot-time images for a fixed, diskless, two-core QEMU PC."""
from pathlib import Path
import struct
import subprocess

from bridge.run import check

CORE = 0x12000000
IMAGE = 0x1000000
RAMDISK = 0xa000000
CMD = (b"console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 loglevel=6 "
       b"nr_cpus=1 nosmp noapic nolapic pnpacpi=off 8250.nr_uarts=2 "
       b"random.trust_cpu=on panic=-1 theseus.disposable=retirecpu\0")


def prepare(root, kernel, *, rejoin=False):
    asm = Path("rejoin/boot.S" if rejoin else "retirecpu/boot.S").resolve()
    ld = Path("host/boot.ld").resolve()
    subprocess.run(["as","--32",asm,"-o","boot.o"],cwd=root,check=True)
    subprocess.run(["ld","-m","elf_i386","-T",ld,"boot.o","-o","boot.elf"],cwd=root,check=True)
    blob = kernel.read_bytes()
    check(blob[514:518]==b"HdrS" and blob[0x211]&1 and
          struct.unpack_from("<H",blob,0x206)[0]>=0x20c, "Linux protected-mode header")
    offset = (1+(blob[0x1f1] or 4))*512
    size = (root/"initrd").stat().st_size
    check(0 < size < 64<<20 and 0 < len(blob)-offset < RAMDISK-IMAGE, "image size")
    check(struct.unpack_from("<Q",blob,0x258)[0]==IMAGE and
          struct.unpack_from("<I",blob,0x260)[0] <= RAMDISK-IMAGE, "load addresses")
    check(0<(root/"core.bin").stat().st_size<65536, "receiver image")
    # Linux boot_params. Advertise only the low 256 MiB as allocatable.
    page = bytearray(4096)
    end = 0x202+blob[0x201]
    check(0x264<=end<0x290,"setup length")
    page[0x1f1:end] = blob[0x1f1:end]
    page[0x210] = 0xff
    struct.pack_into("<III",page,0x214,IMAGE,RAMDISK,size)
    struct.pack_into("<I",page,0x228,0x71000)
    e820 = [(0,639<<10,1),(639<<10,385<<10,2),(1<<20,255<<20,1),(256<<20,64<<20,2)]
    cmd=CMD
    if rejoin:
        e820[:1]=[(0,0x9000,1),(0x9000,4096,2),(0xa000,599<<10,1)]
        cmd=CMD.replace(b"nosmp noapic nolapic ",b"maxcpus=1 ")
        cmd=cmd[:-1]+b" theseus.ap=1\0"
    page[0x1e8]=len(e820)
    for i,row in enumerate(e820):
        struct.pack_into("<QQI",page,0x2d0+i*20,*row)
    (root/"params").write_bytes(page+cmd)
    (root/"linux.bin").write_bytes(blob[offset:])


def machine(root):
    args = ["-machine","pc","-cpu","max","-accel","tcg","-m","320",
            "-smp","2,sockets=1,cores=2,threads=1","-display","none","-no-reboot",
            "-nic","none","-monitor","none","-kernel",str(root/"boot.elf"),
            "-object","memory-backend-memfd,id=exchange,size=1M,share=on",
            "-device","ivshmem-plain,addr=4,memdev=exchange"]
    for path,address in (("params",0x200000),("linux.bin",IMAGE),("initrd",RAMDISK),("core.bin",CORE)):
        args+=["-device",f"loader,file={root/path},addr={address:#x},force-raw=on"]
    if (root/"tail").exists():
        check((root/"tail").stat().st_size==32768,"native input tail")
        args += ["-device", f"loader,file={root/'tail'},addr=0x121f0000,force-raw=on"]
    return args
