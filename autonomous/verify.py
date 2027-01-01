"""Reconcile register snapshots, private memory, console messages and the TCP trace."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from bridge.run import check
from bridge.verify import snapshots
from rejoin.verify import STAGES, VECTOR, identities, registers, wire_clock
from relay.verify import Mismatch
from retirecpu.verify import verify as handoff


def processors(data, halt, adopt):
    x, samples = data["autonomous"], data["samples"]
    check(set(x) == {"events", "maps", "candidate", "refused", "retry", "final",
                     "vector", "wire_us"} and "rejoin" not in data, "unexpected transfer controls")
    check(data["status"]=="running" and not data["qmp_events"],"machine event")
    check(set(samples)==set(STAGES)|{"handoff"} and x["vector"]==VECTOR, "vector or samples")
    identities(x["maps"])
    registers(samples)
    check(samples["handoff"][1] == data["header"], "changed mailbox")
    _, middle, end = snapshots(data["initial"],bytes.fromhex(data["nonce"]))
    header = bytearray.fromhex(data["header"])
    seal = header[480:].hex()
    header[8:144] = middle
    header[480:] = sha256(header[8:480]).digest()
    check(header.hex()==x["candidate"] and x["final"]==end.hex(),"checkpoint memory")
    expected = [("linux","autonomous-release "+seal),("theseus","autonomous-halt "+seal)]
    check(type(x["retry"]) is bool, "retry mode")
    if x["retry"]:
        expected.append(("theseus","autonomous-retry 0"))
        header[103] ^= 1
        check(x["refused"] == header.hex(),"wrong rejected candidate")
    else:
        check(x["refused"] == "00"*512,"unexpected rejected copy")
    expected.extend([("theseus","autonomous-staged 0"),("theseus","autonomous-active 1"),
                     ("theseus","autonomous-finished 1")])
    events = x["events"]
    check(expected == [(owner,line) for _,owner,line in events], "console proof")
    check(all(type(r[0]) is int for r in list(samples.values())+events), "observation clock")
    release, receipt, *retry, stage, start, complete = [r[0] for r in events]
    trace = data["timeline"]
    mid, final = [t for t,_,line in trace if line.startswith("retirecpu-state theseus ")]
    running, parked, staged, active, finished = (samples[k][0] for k in STAGES)
    check(trace[0][0] < running < trace[1][0] < release <= halt <= parked <=
          samples["handoff"][0] < adopt, "Linux halt window")
    check(halt <= receipt < adopt <= mid <= stage <= staged < start <= active < final,
          "CPU handoff window")
    check(not retry or mid <= retry[0] <= stage, "retry order")
    check(final <= trace[-2][0] <= complete <= trace[-1][0] < finished, "completion order")
    wire_clock(data, active, section="autonomous")


def verify(data):
    check(not data["reject"],"expected a completed trial")
    result = handoff(data, processor_check=processors)
    return result + (", recovered damaged copy" if data["autonomous"]["retry"] else "")


def controls(data):
    count = 0

    def alter(path, value):
        nonlocal count
        bad = deepcopy(data)
        cursor = bad
        for key in path[:-1]:
            cursor = cursor[key]
        cursor[path[-1]] = value
        try:
            verify(bad)
        except (ValueError, IndexError, KeyError, Mismatch):
            count += 1
            return
        raise AssertionError(f"accepted alteration to {path}")

    x = data["autonomous"]
    for path, rows in [(("timeline",),data["timeline"]),(("autonomous","events"),x["events"])]:
        for i in range(len(rows)):
            alter(path,rows[:i]+rows[i+1:])
    alter(("autonomous","grants"),["A","B","C"])
    alter(("autonomous","retry"),not x["retry"])
    for key in ("refused","candidate","final","vector"):
        alter(("autonomous",key),("01" if x[key].startswith("00") else "00")+x[key][2:])
    for field in range(3):
        alter(("autonomous","maps",1,1,field),x["maps"][1][0][field])
    for stage in STAGES:
        for i,cpu in enumerate(data["samples"][stage][1]):
            alter(("samples",stage,1,i,"HLT"),1-cpu["HLT"])
    for stage,i,key,bit in [("parked",1,"RFL",512),("staged",1,"RIP",1),
                            ("active",1,"EIP",1<<30),("finished",0,"EIP",1)]:
        alter(("samples",stage,1,i,key),data["samples"][stage][1][i][key]^bit)
    for stage in ("parked","staged","active"):
        alter(("samples",stage,0),data["samples"]["finished"][0])
    alter(("samples","handoff",1),"00"*512)
    for name in ("RESET","STOP","SHUTDOWN"):
        alter(("qmp_events",),[name])
    if data["tcp"]:
        packets = data["peer"]["packets"]
        alter(("peer","packets"),packets[:1]+packets)
        alter(("peer","packets"),packets[:-1])
        alter(("autonomous","wire_us"),0)
        limit = data["samples"]["active"][0]-x["wire_us"]
        alter(("peer","packets"),[[min(t,limit),*r] for t,*r in packets])
    if data["native"]:
        alter(("resume","active",0),32768)
        alter(("resume","stdout"),"0 65536\n")
        alter(("frame",),"")
    return count


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("files",nargs="+",type=Path)
    for path in p.parse_args().files:
        item = json.loads(path.read_text())
        print(path.name,verify(item),f"({controls(item)} controls)")
