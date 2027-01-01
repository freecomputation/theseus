"""Order the guest's memory checks against observed CPU and workload state."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from autonomous import verify as transfer
from bridge.run import check
from . import memory


def verify(data):
    check(data["tcp"] and data["native"], "need both workloads")
    summary = transfer.verify(data)
    ram, samples = data["reclaim"], data["samples"]
    check(set(ram)=={"before","after","events","read_us","scanned"}, "memory evidence")
    check([(who,line) for _,who,line in ram["events"]] == [
        ("theseus","reclaim-start 65280"), ("theseus","reclaim-clean 65280")],
        "missing scrub or successful readback")
    begin, clean = [t for t,_,_ in ram["events"]]
    read = ram["read_us"]
    complete, pair = ram["scanned"]
    check(all(type(v) is int for v in [begin,clean,read,complete]), "scan clock")
    resumed = data["autonomous"]["events"][-2][0]
    final = [t for t,_,line in data["timeline"] if line.startswith("retirecpu-state theseus ")][-1]
    check(samples["staged"][0] <= read < resumed <= samples["active"][0] <
          begin < clean <= final < samples["finished"][0] < complete, "memory phase order")
    check(pair==samples["finished"][1], "processors moved during memory scan")
    memory.verify(data)
    return summary + ", 65280 pages checked, 165 reused"


def controls(data):
    count = transfer.controls(data) + memory.controls(data)
    ram = data["reclaim"]
    for path, value in [
        (("events",), ram["events"][1:]),
        (("events",), ram["events"][::-1]),
        (("events",0,0), data["samples"]["active"][0]),
        (("events",1,0), data["samples"]["finished"][0]),
        (("events",1,1), "linux"),
        (("events",1,2), "reclaim-clean 65279"),
        (("read_us",), data["samples"]["active"][0]),
        (("scanned",0), data["samples"]["finished"][0]),
        (("scanned",1,1,"HLT"),0),
    ]:
        bad = deepcopy(data)
        target = bad["reclaim"]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        try:
            verify(bad)
        except ValueError:
            count += 1
            continue
        raise AssertionError(f"accepted alteration to {path}")
    return count


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+", type=Path)
    for path in p.parse_args().files:
        record = json.loads(path.read_text())
        print(path.name, verify(record), f"({controls(record)} controls)")
