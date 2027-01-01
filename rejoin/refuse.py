"""Inject a wrong grant into each of three fresh, diskless CCM runs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

from bridge.run import check, program
from bridge.verify import snapshots
from retirecpu.run import build, run
from .verify import VECTOR, EVENTS, identities


def verify(data, key):
    k = "ABC".index(key)
    x, samples = data["rejoin"], data["samples"]
    check(x["deny"] == key and x["vector"] == VECTOR, "fixture")
    check(data["status"] == "running" and not data["qmp_events"], "machine event")
    check(not data["tcp"] and not data["native"] and not data["reject"], "wrong workload")
    identities(x["maps"])
    a,b,_ = snapshots(data["initial"], bytes.fromhex(data["nonce"]))
    header = bytearray(512)
    header[:172] = b"TCPU0001"+a+program(data["initial"])
    header[480:] = sha256(header[8:480]).digest()
    check(header.hex() == data["header"] == samples["handoff"][1], "mailbox")
    check(x["middle"] == (b.hex() if k else "00"*136) and x["final"] == "00"*136,
          "progress after refusal")
    check([v for _,v in x["events"]] == EVENTS[:k+1] and
          [v for _,v in x["grants"]] == list("ABC"[:k])+["!"], "wrong gate")
    timeline = data["timeline"]
    times = [t for t,_,_ in timeline]
    check(times == sorted(times), "timestamp order")
    release, halted = timeline[1][2], timeline[4][2]
    check(re.fullmatch(r"retirecpu-release linux [0-9]\S+",release) and
          re.fullmatch(r"\[\s*\d+\.\d+\] reboot: System halted",halted), "linux exit")
    expected = [("theseus","retirecpu-ready theseus 4261412864"), ("linux",release),
                ("linux","retirecpu-state linux "+a.hex()), ("linux","retirecpu-halt linux"),
                ("linux",halted)]
    if k:
        expected += [("theseus","retirecpu-adopt theseus"), ("theseus","retirecpu-state theseus "+b.hex())]
    expected += [("theseus","retirecpu-fail grant")]
    check([(who,line) for _,who,line in timeline]==expected, "unexpected execution")
    for i, stage in enumerate(("handoff","staged","active")[:k+1]):
        t = x["grants"][i][0]
        check(max(x["events"][i][0], samples[stage][0]) <= t < times[-1], "grant clock")
        if i:
            check(x["grants"][i-1][0] < x["events"][i][0], "early transition")
    linux = samples["parked"][1][1]
    check(linux["HLT"] == 1 and linux["RFL"] & 512 == 0 and linux["CPL"] == 0 and
          times[3] <= samples["parked"][0] <= samples["handoff"][0], "linux halt")
    if k:
        check(samples["staged"][1][1] == linux and x["grants"][0][0] < times[5],
              "premature restart")
    finished, cpus = samples["finished"]
    check(finished > times[-1] and all(c["HLT"] == 1 for c in cpus), "processors still active")
    if k < 2:
        check("active" not in samples and cpus[1] == linux, "linux processor restarted")
    else:
        bsp, ap = samples["active"][1]
        check(bsp == cpus[0] and bsp["HLT"] == 1 and ap["HLT"] == 0 and
              "EIP" in ap and "EIP" in cpus[1], "AP refusal")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",type=Path)
    mode.add_argument("--save",type=Path)
    args = p.parse_args()
    if args.save:
        args.save.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if args.save:
            build(root,1000,False,False,rejoin=True)
        for key in "ABC":
            name = key.lower()+".json"
            data = (run(root,1000,deny=key) if args.save else json.loads((args.check/name).read_text()))
            verify(data,key)
            if args.save:
                with (args.save/name).open("x") as f:
                    json.dump(data,f,indent=2)
                    f.write("\n")
            print("verified refusal at gate",key)
