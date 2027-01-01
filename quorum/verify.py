"""Recompute the exact three images and replay the full reuse evidence."""
from copy import deepcopy
import json
from pathlib import Path
from bridge.run import check
from reclaim import verify as ram, refuse
from retirecpu.display import conclusions
from .run import FAILURE

def verify(data, slot):
    if slot == 4:
        return refuse.verify(data, failure=FAILURE, before_active=True)
    ram.verify(data)
    v = data["vote"]
    check(type(v["fault"]) is int and v["fault"]==slot and slot in range(4), "case")
    check(data["autonomous"]["retry"] == (slot==1), "source retry")
    good = data["autonomous"]["candidate"]
    images = bytearray.fromhex(good*3)
    if slot:
        images[512*(slot-1)+103] ^= 1
    check(v["before"]==images.hex(), "pre-vote mismatch")
    check(v["after"]==[good]*3, "incomplete restoration")
    return " / ".join(conclusions(data))

def controls(data, slot):
    if slot == 4:
        tests = [dict(data,timeline=data["timeline"][:-1]),
                 dict(data,timeline=data["timeline"]+[[999999999,"theseus","reclaim-start 65280"]])]
        bad = deepcopy(data)
        bad["timeline"][-1][2] = "retirecpu-fail dirty page"
        tests.append(bad)
    else:
        tests = []
        for i in range(3):
            for key in ("before","after"):
                bad = deepcopy(data)
                v = bad["vote"]
                if key=="before":
                    raw = bytearray.fromhex(v[key])
                    raw[i*512+103] ^= 1
                    v[key] = raw.hex()
                else:
                    v[key][i] = "00"*512
                tests.append(bad)
        bad = deepcopy(data)
        bad["vote"]["fault"] = (slot+1)%4
        tests.append(bad)
    for bad in tests:
        try:
            verify(bad,slot)
        except ValueError:
            continue
        raise AssertionError("accepted altered evidence")
    return len(tests)

if __name__ == "__main__":
    import sys
    root = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/"results"
    for slot in range(5):
        data = json.loads((root/f"slot{slot}.json").read_text())
        print(slot,verify(data,slot),controls(data,slot),"alterations rejected")
