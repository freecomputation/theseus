"""Check the pinned binaries, CPU wait sites, refusal trials and recorded PTY."""
import json
from pathlib import Path
import re

from bridge.run import check
from capstone.film import screens
from retirecpu.archive import LINUX
from retirecpu.boot import CORE
from retirecpu.display import row, conclusions
from . import refuse
from .verify import verify, controls
from .watch import Monitor

ROOT = Path(__file__).parent
BOOT = "61042b2d855061804c9a5f59b78dc208d934853757ae4f5e46cab633f1c9d76f"
# SHA-256 and offsets after the CPU 0 park and CPU 1 success HLT instructions.
IMAGES = {
    False: ("3c5c1d20c7281ce2e40d96034c03959126a3ddfcd6934749546751bbfe66e75d", 0x1233, 0xdd2),
    True: ("1c4c2f7a4772cc985dcbf77474383d36e3e3fcd4c5de69f2226413f595690deb", 0x1674, 0x1512),
}


def pinned(data, release, full, deny=None):
    image, idle, done = IMAGES[full]
    images = data["images"]
    check(images["boot.elf"] == BOOT and images["core.bin"] == image and
          images["linux.bin"] == LINUX[release], "archived build")
    check(data["native"] == data["tcp"] == full and
          data["timeline"][1][2] == f"retirecpu-release linux 6.12.{release}+deb13-cloud-amd64",
          "archived mode or release")
    samples = data["samples"]

    def pc(stage, cpu, offset):
        check(samples[stage][1][cpu]["EIP"] == CORE+offset, f"{stage} instruction")

    # gcc 14.2.0 / binutils 2.44. 0x662 polls the commit, 0x1a2 reads
    # the status of the control UART. Failure parks at offset 0x122.
    pc("running",0,0x662)
    pc("parked",0,0x1a2)
    if deny != "A":
        pc("staged",0,0x1a2)
    if deny in ("A","B"):
        pc("finished",0,0x122)
    else:
        pc("active",0,idle)
        pc("active",1,0x1a2)
        pc("finished",0,idle)
        pc("finished",1,0x122 if deny else done)


def terminal(data, count):
    path = ROOT/"results/theseus-cpu-reuse.cast"
    check(len(list(screens(path)))>10, "missing PTY events")
    text = "".join(json.loads(line)[2] for line in path.read_text().splitlines()[1:])
    body, end = text.replace("\r\n","\n").split("\x1b[H\x1b[2J\x1b[3J")
    check("cat demo/quote.txt\n"+Path("demo/quote.txt").read_text() in end, "quotation")
    lines = body.split("python3 -um rejoin.run -o build/rejoin.json\n")[1].splitlines()
    check(lines[0]=="building two-cpu server   cpu 0 theseus   cpu 1 linux","terminal start")
    for i,who in enumerate(("client","server"),1):
        check(re.fullmatch(who+r" qemu pid [0-9]+", lines[i]),"process")
    result = []
    rip = data["samples"]["parked"][1][1]["RIP"]
    for t, owner, line in data["timeline"]:
        if line.startswith("retirecpu-release"):
            result.append("qmp      linux and theseus both executing")
        if line.startswith("retirecpu-adopt"):
            result.extend([f"qmp      cpu 1  hlt=1  if=0  rip={rip:#x}",
                           "gate     linux halted on cpu 1   release cpu 0"])
        if line not in Monitor.quiet:
            result.append(row(t,owner,line,linux=1))
        if line.startswith("retirecpu-state theseus ") and line.split()[-1]==data["rejoin"]["middle"]:
            result.extend(["gate     step 1554 verified   permit cpu 1 init + sipi",
                           "gate     cpu 0 parked   cpu 1 in theseus   release cpu 1"])
    result.append("qmp      both processors parked in theseus")
    result.extend(list(conclusions(data))[:-1])
    result.append(f"verify   cpu 1 reused   vm resets=0   rejected {count} altered captures")
    result.append("freecomputation / theseus $ clear")
    actual = [re.sub(r"^\s*\d+\.\d{3}  (?=qmp |gate )","",line) for line in lines[3:]]
    check(actual == result, "terminal evidence")


if __name__ == "__main__":
    cases = {"ccm":107, "full-107":107, "full-117":117, "recorded":107}
    total = 0
    nonces = set()
    for name, release in cases.items():
        data = json.loads((ROOT/f"results/{name}.json").read_text())
        pinned(data,release,name!="ccm")
        nonces.add(data["nonce"])
        summary = verify(data)
        n = controls(data)
        total += n
        if name == "recorded":
            terminal(data,n)
        print(name,summary)
    check(len(nonces)==len(cases), "duplicate workload identity")
    for key in "ABC":
        data = json.loads((ROOT/f"failures/{key.lower()}.json").read_text())
        pinned(data,107,False,key)
        refuse.verify(data,key)
    print(f"verified terminal session, three live refusals, {total} replay controls")
