"""Boot a diskless, NIC-free QEMU guest. No guest commands run on the host."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from relay.verify import portable_states, check, Mismatch


def validate(log):
    roots = re.findall(r"^root (\w) pid=1 dev=(\d+) init=\d+ shell=(\w+) boot=([0-9a-f-]{36})$", log, re.M)
    check(len(roots)==2 and [r[0] for r in roots]==["a","b"] and
          [r[2] for r in roots]==["busybox","dash"],"wrong userspace")
    check(roots[0][1]!=roots[1][1] and roots[0][3]==roots[1][3],"root or boot identity")
    sockets = re.findall(r"^established inode=(\d+) queued=136$",log,re.M)
    check(len(sockets)==2 and sockets[0]==sockets[1],"socket changed")
    final = re.findall(r"^roots-pass worker=(\d+) retired=unmounted$",log,re.M)
    check(len(final)==1,"incomplete transition")
    lines = re.findall(r"^worker (\d) pid=(\d+) phase=(\w) root=(\d+) steps=(\d+)$",log,re.M)
    records = re.findall(r"^record (\d) ([0-9a-f]+)$",log,re.M)
    states = portable_states()
    check(len(lines)==len(records)==6,"wrong number of records")
    for n in range(1,7):
        phase,device,_,_ = roots[int(n>3)]
        count = int.from_bytes(states[n][56:64],"big")
        check(lines[n-1]==(str(n),final[0],phase,device,str(count)),"worker changed")
        check(records[n-1]==(str(n),states[n].hex()),"ccm mismatch")
    kernels = re.findall(r"^Linux (\S+)$",log,re.M)
    check(len(kernels)==2 and kernels[0]==kernels[1],"kernel changed")
    markers = ["root a ", "worker 3 ", "established inode=", "root b ",
               "established inode=", "record 3 ", "worker 4 ", "roots-pass "]
    for token in markers:
        head,found,log=log.partition(token)
        check(found,"out of order transition")


def negatives(log):
    cases = (r"boot=([0-9a-f])", r"inode=(\d)", r"queued=(\d)",
             r"record 3 ([0-9a-f])", r"worker 4 pid=(\d)", r"root b pid=1 dev=(\d)")
    for marker in cases:
        m = re.search(marker, log)
        replacement = "1" if m[1] == "0" else "0"
        shadow = log[:m.start(1)] + replacement + log[m.end(1):]
        try:
            validate(shadow)
        except Mismatch:
            continue
        raise RuntimeError("accepted altered "+marker)
    print("verified six ccm snapshots, 816 bytes, one record queued across pivot and exec")
    print("rejected six altered transcripts")


def run(root):
    subprocess.run(["sh","userspace/build.sh",root],check=True)
    cmd=[os.environ.get("QEMU","qemu-system-x86_64"),"-accel","tcg","-cpu","max",
         "-m","192","-nodefaults","-display","none","-serial","stdio","-nic","none",
         "-monitor","none","-no-reboot","-kernel",os.environ["KERNEL"],
         "-initrd",str(root/"initrd"),"-append",
         "console=ttyS0 quiet panic=-1 random.trust_cpu=on theseus.disposable=1 THESEUS_LAB=roots"]
    log=root/"serial"
    with log.open("wb") as serial:
        guest=subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=serial,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+120
            while time.monotonic()<deadline and guest.poll() is None:
                text=log.read_text(errors="replace")
                if any(t in text for t in ("retired=unmounted\n","roots-error","Kernel panic","panic:")):
                    break
                time.sleep(.1)
        finally:
            guest.kill()
            guest.wait()
    text=log.read_text(errors="replace")
    print(text,flush=True)
    validate(text)
    negatives(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", type=Path, nargs="+", help="check existing logs without qemu")
    args = parser.parse_args()
    if args.check:
        for path in args.check:
            text = path.read_text()
            validate(text)
            negatives(text)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp).resolve())
