"""Explain the verified memory map of a single observed server."""
import argparse
import json
from pathlib import Path

from .verify import verify
from .memory import ACTIVE, TASK, PAGE, PAGES
from retirecpu.display import conclusions


def report(data):
    verify(data)
    ram = data["reclaim"]
    old = ram["before"]
    present = sum(int(value,16) & 1 for _,value in old["entries"])
    zero = sum(size for _,size,_ in ram["after"]["zero"])//PAGE
    boot = data["timeline"][1][2].split()[-1]
    end = data["timeline"][-1][2].split()
    yield f"linux {boot}   cpu 1 halted"
    yield f"page table root   {old['root']:#010x}   {present} present entries -> zero page"
    yield ""
    yield "theseus   physical memory after both virtual cpus parked"
    yield ""
    yield "address range               pages   use"
    for lo,hi,label in [
        (1<<20,ACTIVE,"zero"),
        (ACTIVE,ACTIVE+PAGES*PAGE,"cksum user memory"),
        (ACTIVE+PAGES*PAGE,TASK,"zero"),
        (TASK,TASK+5*PAGE,"ccm interpreter and state"),
        (TASK+5*PAGE,256<<20,"zero"),
    ]:
        yield f"{lo:#010x} - {hi-1:#010x}    {(hi-lo)//PAGE:5,d}   {label}"
    yield ""
    yield f"read back 255 MiB   {zero:,} zero pages   {PAGES+5} pages allocated"
    yield "ccm      linux 777 -> theseus 1554 -> "+end[1].split("=")[1]+"   "+end[2]
    yield from list(conclusions(data))[:-1]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture",type=Path)
    for line in report(json.loads(p.parse_args().capture.read_text())):
        print(line)
