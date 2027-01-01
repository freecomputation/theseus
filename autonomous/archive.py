"""Cross-check the terminal, the exact archived binaries and the live refusal cases."""
import json
from pathlib import Path
import re

from bridge.run import check
from capstone.film import screens
from rejoin.archive import BOOT
from retirecpu.archive import LINUX
from retirecpu.boot import CORE
from retirecpu.display import row, conclusions
from . import refuse, standalone
from .verify import verify, controls
from .watch import Observer

ROOT = Path(__file__).parent
IMAGES = {
    False: ("5ab6a597198ec9afb125bff59e44dc3ca2d66c77ebd8d49c7dd284500cce5f13",0x1da6),
    True: ("58f5aeb87b8b7dba4bd771bfebf328ce8ff74e892ec7da2b22afe3939aa9d1f7",0x1db8)
}


def pin(data, release, retry):
    digest, parked = IMAGES[retry]
    images = data["images"]
    check(data["native"] and data["tcp"] and data["autonomous"]["retry"] == retry,
          "unexpected mode")
    check(images["boot.elf"] == BOOT and images["core.bin"] == digest and
          images["linux.bin"] == LINUX[release], "unexpected image")
    check(data["timeline"][1][2] == f"retirecpu-release linux 6.12.{release}+deb13-cloud-amd64",
          "Linux build")
    # Addresses from the disassembly of the two recorded gcc 14.2 receivers.
    for stage, index, sites in (("running",0,{0x947,0x9da}),("parked",0,{0x947,0x9da,0x112}),
                                ("staged",0,{0x112}),("active",0,{parked}),("active",1,{0x112}),
                                ("finished",0,{parked}),("finished",1,{0x1af2})):
        check(data["samples"][stage][1][index]["EIP"]-CORE in sites,stage+" instruction site")


def console_controls(data, fn):
    def reject(bad):
        try:
            fn(bad)
        except (ValueError, IndexError, KeyError):
            return
        raise AssertionError("accepted altered console evidence")
    lines = data["timeline"]
    for i in range(len(lines)):
        reject(dict(data,timeline=lines[:i]+lines[i+1:]))
    for key, value in (("-qmp","stdio"),("-monitor","stdio"),("-serial","stdio"),
                       ("-chardev","socket,id=grant,fd=7"),("-nic","user")):
        reject(dict(data,args=data["args"]+[key,value]))
    return len(lines)+5


def terminal(solo, data, n):
    path = ROOT/"theseus-autonomous.cast"
    check(len(list(screens(path)))>20,"missing PTY frames")
    text = "".join(json.loads(line)[2] for line in path.read_text().splitlines()[1:])
    first, second, end = text.replace("\r\n","\n").split("\x1b[H\x1b[2J\x1b[3J")
    check("cat demo/quote.txt\n"+Path("demo/quote.txt").read_text() in end,"quotation")
    close = "freecomputation / theseus $ clear"
    first = first.split("python3 -um autonomous.standalone --native -o build/s.json\n")[1].splitlines()
    check(first[0]=="server   qmp=off   monitor=none   nic=none   stdin=/dev/null"
          and re.fullmatch("standalone qemu pid [0-9]+",first[1]), "standalone process")
    check(first[2:]==[standalone.display(*r) for r in solo["timeline"]]+[standalone.verify(solo),close],
          "standalone console rows")
    lines = second.split("python3 -um autonomous.run --retry -o build/auto.json\n")[1].splitlines()
    check(lines[:2] == ["building server and linux tcp peer   qmp observation only",
                        "test     flip bit 0 of byte 103 in the first copy at step 1554"], "build and fault")
    for i,role in enumerate(("client","server"),2):
        check(re.fullmatch(role+" qemu pid [0-9]+",lines[i]),"QEMU processes")
    check(lines[4]=="server   console linked inside vm   no host grants","wiring")
    expected = []
    for t,owner,line in data["timeline"]:
        if line not in Observer.quiet:
            expected.append((t,row(t,owner,line,linux=1)))
    for t,_,line in data["autonomous"]["events"]:
        if line.startswith("autonomous-halt "):
            expected.append((t,f"{t/1e6:7.3f}  theseus  halt line received   seal {line.split()[-1][:16]}"))
        if line=="autonomous-retry 0":
            expected.append((t,f"{t/1e6:7.3f}  theseus  bad copy rejected   retry from live state"))
    rip = data["samples"]["parked"][1][1]["RIP"]
    fields = {"running":"linux and theseus both executing",
              "parked":f"cpu 1  hlt=1  if=0  rip={rip:#x}",
              "staged":"cpu 1 still halted   step 1554 saved by cpu 0",
              "active":"cpu 0 parked   cpu 1 executing theseus",
              "finished":"both processors parked in theseus"}
    for key, label in fields.items():
        expected.append((data["samples"][key][0],"qmp      "+label))
    expected = [v for _,v in sorted(expected,key=lambda r:r[0])]
    expected += list(conclusions(data))[:-1]
    expected += [f"verify   cpu 1 reused   vm resets=0   rejected {n} altered captures",close]
    actual = [re.sub(r"^\s*\d+\.\d{3}  (?=qmp )","",line) for line in lines[5:]]
    check(actual==expected,"recorded trial mismatch")


if __name__ == "__main__":
    total = negative = 0
    nonces = set()
    for name in ("linux-107","linux-117","recorded"):
        solo = json.loads((ROOT/f"plain/{name}.json").read_text())
        print(name,standalone.verify(solo))
        check(solo["native"] and f"6.12.{117 if name.endswith('117') else 107}+" in solo["timeline"][1][2],
              "standalone profile")
        negative += console_controls(solo,standalone.verify)
        nonces.add(solo["nonce"])
    for key in refuse.FAILURES:
        case = json.loads((ROOT/f"failures/{key}.json").read_text())
        print(refuse.verify(case,key))
        negative += console_controls(case,lambda item: refuse.verify(item,key))
        nonces.add(case["nonce"])
    for name in ("full-107","full-117","retry-107","retry-117","recorded"):
        data = json.loads((ROOT/f"results/{name}.json").read_text())
        print(name,verify(data))
        pin(data,117 if name.endswith("117") else 107,not name.startswith("full"))
        n = controls(data)
        total += n
        nonces.add(data["nonce"])
    check(len(nonces)==10,"repeated trial nonce")
    terminal(solo,data,n)
    print(f"verified terminal, {total} instrumented and {negative} console replay controls")
