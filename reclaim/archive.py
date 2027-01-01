"""Replay the VM evidence and match both terminal commands to the recorded run."""
import json
from pathlib import Path
import re

from bridge.run import check
from capstone.film import screens
from rejoin.archive import BOOT
from retirecpu.archive import LINUX
from retirecpu.boot import CORE
from retirecpu.display import row
from . import refuse
from .inspect import report
from .run import results
from .verify import verify, controls
from .watch import Observer, progress

ROOT = Path(__file__).parent
# gcc 14.2 receiver and the instruction immediately after CPU 0's HLT.
IMAGES = {
    False: ("23c290dfdd575c93d5fabb38836b5a4b81f207381571195bc319322c3818195e",0x1eb9),
    True: ("250bc079ad226008a38bf73ff990e6da8e4f49202b25b502b131a868b11de7f8",0x1ecb),
}


def pin(data, patch, fault, initial):
    digest, parked = IMAGES[fault]
    images = data["images"]
    check(data["initial"]==initial and data["autonomous"]["retry"]==fault, "trial mode")
    check(images["boot.elf"]==BOOT and images["linux.bin"]==LINUX[patch] and
          images["core.bin"]==digest, "guest binary")
    check(data["timeline"][1][2]==f"retirecpu-release linux 6.12.{patch}+deb13-cloud-amd64",
          "guest release")
    # Console polling, observation delay and both post-HLT instruction sites.
    for stage, cpu, sites in [
        ("running",0,{0x967,0x9fa}), ("parked",0,{0x967,0x9fa,0x112}),
        ("staged",0,{0x112}), ("active",0,{parked}), ("active",1,{0x112}),
        ("finished",0,{parked}), ("finished",1,{0x1bf2}),
    ]:
        check(data["samples"][stage][1][cpu]["EIP"]-CORE in sites, stage+" site")


def terminal(data, n):
    path = ROOT/"theseus-ram-reuse.cast"
    check(len(list(screens(path)))>20,"missing terminal frames")
    text = "".join(json.loads(line)[2] for line in path.read_text().splitlines()[1:])
    first, second, end = text.replace("\r\n","\n").split("\x1b[H\x1b[2J\x1b[3J")
    prompt = "freecomputation / theseus $ "
    close = prompt+"clear"
    check(end == prompt+"cat demo/quote.txt\n"+Path("demo/quote.txt").read_text()+prompt, "quotation")
    check(second.splitlines()==[prompt+"python3 -m reclaim.inspect build/ram.json",
                                *report(data),close], "memory map")
    lines = first.splitlines()
    check(lines[0]==prompt+'"$QEMU" --version | head -1' and
          lines[1].startswith("QEMU emulator version 10.0.13 ") and
          lines[2]==prompt+"python3 -um reclaim.run --retry -o build/ram.json", "commands")
    check(lines[3:5]==["building server and linux tcp peer   qmp observation only",
                       "test     flip bit 0 of byte 103 in the first copy at step 1554"], "mode")
    for i,role in enumerate(("client","server"),5):
        check(re.fullmatch(role+" qemu pid [0-9]+",lines[i]),"vm process")
    check(lines[7]=="server   console linked inside vm   no host grants","wiring")
    expected = [(t,row(t,owner,line,linux=1)) for t,owner,line in data["timeline"]
                if line not in Observer.quiet]
    for t,_,line in data["autonomous"]["events"]:
        if line.startswith("autonomous-halt "):
            expected.append((t,f"{t/1e6:7.3f}  theseus  halt line received   seal {line.split()[-1][:16]}"))
        if line=="autonomous-retry 0":
            expected.append((t,f"{t/1e6:7.3f}  theseus  bad copy rejected   retry from live state"))
    for t,_,line in data["reclaim"]["events"]:
        expected.append((t,progress(t,line)))
    root = data["reclaim"]["before"]["root"]
    expected.append((data["reclaim"]["read_us"],f"qmp      linux page table at {root:#x}"))
    rip = data["samples"]["parked"][1][1]["RIP"]
    for key, label in [
        ("running","linux and theseus both executing"),
        ("parked",f"cpu 1  hlt=1  if=0  rip={rip:#x}"),
        ("staged","cpu 1 still halted   step 1554 saved by cpu 0"),
        ("active","cpu 0 parked   cpu 1 executing theseus"),
        ("finished","both processors parked in theseus"),
    ]:
        expected.append((data["samples"][key][0],"qmp      "+label))
    # QMP lines print the clock after the query, not the sample timestamp.
    actual = [re.sub(r"^\s*\d+\.\d{3}  (?=qmp )","",line) for line in lines[8:]]
    rendered = [v for _,v in sorted(expected,key=lambda r:r[0])]
    check(actual==rendered+list(results(data,n))+[close],"live terminal rows")


if __name__ == "__main__":
    dirty = json.loads((ROOT/"failures/dirty.json").read_text())
    print("dirty",refuse.verify(dirty))
    check("6.12.107+" in dirty["timeline"][1][2],"refusal release")
    total = refuse.controls(dirty)
    seen = {dirty["nonce"]}
    for name, patch, fault, initial in [
        ("full-107",107,False,1337), ("full-117",117,False,1465),
        ("retry-107",107,True,4096), ("retry-117",117,True,2177),
        ("recorded",107,True,1000),
    ]:
        item = json.loads((ROOT/f"results/{name}.json").read_text())
        check(item["nonce"] not in seen,"reused trial nonce")
        seen.add(item["nonce"])
        print(name,verify(item))
        pin(item,patch,fault,initial)
        count = controls(item)
        total += count
        if name == "recorded":
            terminal(item,count)
    print(f"verified terminal, six vm trials and {total} altered captures")
