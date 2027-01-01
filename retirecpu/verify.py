"""Offline validation of two-vCPU Linux retirement experiments."""
import argparse
import base64
from copy import deepcopy
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess

from bridge.run import check, program, source
from bridge.verify import snapshots
from relay.verify import inspect_frame, crc_prefix, Mismatch
from .boot import CORE
from .peer import verify_stream


def processors(data, halt, adopt):
    samples = data["samples"]
    before, parked, handoff, finished = [samples[k][0] for k in
                                         ("running", "parked", "handoff", "finished")]
    timeline = data["timeline"]
    check(timeline[0][0] < before < timeline[1][0] and
          halt <= parked <= handoff < adopt <= timeline[-1][0] < finished, "observation order")
    check(samples["handoff"][1] == data["header"], "mailbox changed after halt")
    check(data["status"] == "running" and data["qmp_events"] == [], "machine event")
    for stage in ("running", "parked", "finished"):
        cpu, ap = samples[stage][1]
        check(cpu["CPL"] == 0 and cpu["CR0"] & (1<<31) and cpu["CR3"] and
              0xffffffff80000000 <= cpu["RIP"] < 1<<64, "expected 64-bit linux kernel")
        check(cpu["HLT"] == int(stage != "running"), "linux halt")
        if stage != "running":
            check(cpu["RFL"] & 512 == 0, "linux interrupts enabled")
        check(ap["CPL"] == 0 and ap["CR3"] == 0 and ap["CR0"] & 1 and
              not ap["CR0"] & (1<<31) and CORE <= ap["EIP"] < CORE+65536 and
              ap["HLT"] == int(stage == "finished"), "receiver state")
    check(samples["parked"][1][0] == samples["finished"][1][0], "linux registers changed")


def verify(data, *, processor_check=processors):
    n = data["initial"]
    nonce = bytes.fromhex(data["nonce"])
    check(len(nonce) == 16 and all(type(data[k]) is bool for k in ("reject", "native", "tcp")),
          "identity or mode")
    reject, native, tcp = data["reject"], data["native"], data["tcp"]
    check(not reject or not (native or tcp), "fault mode")
    check(native == ("resume" in data) == bool(data["frame"]) and tcp == ("peer" in data),
          "mode evidence")
    images = data["images"]
    check(set(images) == {"core.bin", "boot.elf", "params", "linux.bin", "initrd"} and
          all(re.fullmatch("[a-f0-9]{64}", s) for s in images.values()), "image manifest")
    a, b, c = snapshots(n, nonce)
    header = bytearray(512)
    header[:172] = b"TCPU0001" + a + program(n)
    timeline = data["timeline"]
    times = [t for t, owner, line in timeline]
    check(all(type(t) is int and t >= 0 for t in times) and times == sorted(times), "clock")
    release = timeline[1][2]
    check(re.fullmatch(r"retirecpu-release linux [0-9]\S+", release), "linux release")
    events = [("theseus", "retirecpu-ready theseus 4261412864"),
              ("linux", release), ("linux", "retirecpu-state linux "+a.hex())]
    carry, network, outcome = [], [], []
    summary = []
    if native:
        buf = base64.b64decode(data["frame"], validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(buf)) as f:
            frame = f.read((512 << 10)+1)
        check(len(frame) == 512 << 10, "native frame length")
        stream = source(nonce)
        inspect_frame(frame, 1, stream[:32768], crc_prefix(0, stream[:16384]))
        digest = sha256(frame).digest()
        header[172:205] = b"\1" + digest
        events.append(("linux", "retirecpu-cksum linux pc=602a9f sha256="+digest.hex()))
        carry = [("theseus", "retirecpu-cksum theseus carried="+digest.hex())]
        result = subprocess.check_output(["cksum"], input=stream, timeout=10).decode()
        length = len(result)
        check(data["resume"] == dict(counters=[0,32768,length,1,1], active=[65536,length,1],
              stdout=result, tail=sha256(stream[32768:]).hexdigest()), "native memory or result")
        outcome = [("theseus", "retirecpu-cksum theseus "+result.strip())]
        summary.append("cksum "+result.strip())
    if tcp:
        records, _, port, gaps = verify_stream(data["peer"], (a, c))
        digest = next(x.split()[-1] for x in data["peer"]["client"]
                      if x.startswith("witness-rx 1 linux "))
        header[205:293] = bytes.fromhex(records[0].split()[-1]+digest) + b"\1"
        events += [("linux", "retirecpu-tcp ready"), ("linux", records[0])]
        network = [("theseus", records[1])]
        summary.append(f"tcp port {port} report gap {gaps[0]} us")
    header[480:] = sha256(header[8:480]).digest()
    if reject:
        header[103] ^= 1
        events.append(("linux", "retirecpu-damage header"))
    check(data["header"] == header.hex(), "unexpected mailbox")
    halt = len(events)
    stopped = timeline[halt+1][2]
    check(re.fullmatch(r"\[\s*\d+\.\d+\] reboot: System halted", stopped), "linux halt message")
    events += [("linux", "retirecpu-halt linux"), ("linux", stopped),
               ("theseus", "retirecpu-adopt theseus")]
    if reject:
        events += [("theseus", "retirecpu-fail header")]
    else:
        events += carry + [("theseus", "retirecpu-state theseus "+s.hex()) for s in (b,c)]
        events += network + outcome + [("theseus", f"retirecpu-pass steps={4*n+3} sum={n*(n+1)//2}")]
    check(events == [(owner, line) for _, owner, line in timeline], "guest output or order")
    processor_check(data, times[halt], times[halt+2])
    return ", ".join(["corrupt state rejected" if reject else f"ccm 777 -> 1554 -> {4*n+3}"] + summary)


def controls(data):
    count = 0

    def reject(bad):
        nonlocal count
        try:
            verify(bad)
        except (ValueError, KeyError, IndexError, Mismatch):
            count += 1
            return
        raise ValueError(f"undetected alteration {count+1}")

    for i in range(len(data["timeline"])):
        bad = deepcopy(data)
        del bad["timeline"][i]
        reject(bad)
    for stage, cpu, field, mask in (("running",0,"HLT",1), ("parked",0,"HLT",1),
                                   ("parked",0,"RFL",512), ("finished",0,"RIP",1),
                                   ("parked",1,"EIP",1<<30), ("finished",1,"HLT",1)):
        bad = deepcopy(data)
        bad["samples"][stage][1][cpu][field] ^= mask
        reject(bad)
    bad = deepcopy(data)
    bad["samples"]["handoff"][0] = bad["samples"]["finished"][0]
    reject(bad)
    bad = deepcopy(data)
    bad["samples"]["handoff"][1] = "00"*512
    reject(bad)
    bad["header"] = "00"*512
    reject(bad)
    reject(dict(data, qmp_events=["RESET"]))
    if data["tcp"]:
        bad = deepcopy(data)
        bad["peer"]["packets"].insert(0,bad["peer"]["packets"][0])
        reject(bad)
        bad = deepcopy(data)
        bad["peer"]["packets"].pop()
        reject(bad)
    if data["native"]:
        bad = deepcopy(data)
        bad["resume"]["active"][0] = 32768
        reject(bad)
        reject(dict(data, frame=base64.b64encode(gzip.compress(bytes(512<<10))).decode()))
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    for path in parser.parse_args().paths:
        evidence = json.loads(path.read_text())
        print(path.name, verify(evidence), f"({controls(evidence)} controls)")
