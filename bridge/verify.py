"""Recalculate the bridge transcript without loading or executing any guest image."""
import argparse
import base64
from copy import deepcopy
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import struct
import subprocess

from .run import NETBSD, check, program, source
from .wire_verify import verify_stream
from relay.verify import inspect_frame, crc_prefix, Mismatch


def snapshots(n, nonce):
    """Reconstruct each register algebraically at these three fixed loop positions."""
    header = b"TCCM0001" + sha256(program(n)).digest() + nonce
    for count, pc, steps in ((194, 5, 777), (388, 2, 1554), (n, 6, 4*n+3)):
        sum_, xor = 0, 0
        for value in range(n, n-count, -1):
            sum_ += value
            xor ^= sum_
        data = header + struct.pack(">QII4Q", steps, pc, int(pc == 6), n-count, 1, sum_, xor)
        yield data + sha256(data).digest()


def verify(data):
    n = data["initial"]
    nonce = bytes.fromhex(data["nonce"])
    check(len(nonce) == 16 and type(data["fault"]) is bool, "identity or mode")
    check(data["netbsd"] == NETBSD and all(re.fullmatch("[a-f0-9]{64}", data[k])
          for k in ("theseus", "linux")), "image manifest")
    a, b, c = snapshots(n, nonce)
    lines = data["serial"]
    check(not any(x in "\n".join(lines) for x in ("panic:", "--db_more--", "fatal protection")),
          "guest failure")
    events = []
    for line in lines:
        if line.startswith("bridge-"):
            events.append(line)
        elif re.search(r"\] NetBSD \d", line):
            check("NetBSD 11.1 (GENERIC)" in line, "kernel release")
            events.append("netbsd banner")
        elif "] root on " in line:
            check("root on sd0a " in line, "wrong root")
            events.append("root")
    check(events and re.fullmatch(r"bridge-release linux [0-9]\S+", events[0]), "linux release")
    expected = [events[0], "bridge-state linux "+a.hex()]
    transport = ["bridge-linux kexec", "bridge-release theseus i386"]
    if data["fault"]:
        check("peer" not in data, "network in fault trial")
        check(not data["frame"], "corrupt transfer emitted state")
        if len(events) > 2 and events[2].startswith("bridge-cksum"):
            check(re.fullmatch("bridge-cksum linux pc=602a9f sha256=[0-9a-f]{64}", events[2]),
                  "unexpected fixture")
            expected.append(events[2])
        expected += ["bridge-test corrupt"] + transport + ["bridge-fail input"]
        check(events == expected, "did not stop on damaged checkpoint")
        check(bytes.fromhex(data["sector"]) == (b"BRIDGE00"+nonce).ljust(512, b"\0"),
              "corrupt transfer modified disk")
        return "rejected damaged state before dispatch and left disk unchanged"
    sector = b"BRIDGE01" + b + program(n)
    carry, output = [], []
    if data["frame"]:
        buf = base64.b64decode(data["frame"], validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(buf)) as f:
            frame = f.read((512 << 10)+1)
        check(len(frame) == 512 << 10, "frame size")
        digest = sha256(frame).digest()
        stream = source(nonce)
        inspect_frame(frame, 1, stream[:32768], crc_prefix(0, stream[:16384]))
        sector += b"\1" + digest
        expected.append("bridge-cksum linux pc=602a9f sha256="+digest.hex())
        carry = ["bridge-cksum theseus carried="+digest.hex()]
        checksum = subprocess.check_output(["cksum"], input=stream, timeout=10).decode().strip()
        output = ["bridge-cksum netbsd "+checksum]
    summary = ""
    last = []
    if "peer" in data:
        check(data["frame"], "missing native evidence")
        records, journal, port, gaps = verify_stream(data["peer"], (a, b, c))
        expected.append(records[0])
        carry.append(records[1])
        last.append(records[2])
        sector += journal
        summary = f", one TCP stream on port {port}, report gaps (us) {gaps}"
    check(bytes.fromhex(data["sector"]) == sector.ljust(512, b"\0"), "handoff sector")
    expected += transport + ["bridge-task ring3 steps=1554", "bridge-state theseus "+b.hex()]
    expected += carry + ["bridge-theseus netbsd", "netbsd banner", "root",
                         "bridge-release netbsd 11.1", "bridge-state received "+b.hex()]
    expected += output + ["bridge-state netbsd "+c.hex()] + last
    expected.append(f"bridge-pass steps={4*n+3} sum={n*(n+1)//2}")
    check(events == expected, "serial state or boot order")
    return f"verified linux 777, theseus 1554, netbsd {4*n+3}" + (f", cksum {checksum}" if output else "") + summary


def controls(data):
    count = 0

    def reject(bad):
        nonlocal count
        try:
            verify(bad)
        except (ValueError, Mismatch):
            count += 1
            return
        raise AssertionError("accepted altered evidence")

    for key in ("nonce", "sector", "netbsd"):
        bad = deepcopy(data)
        bad[key] = bytes([int(data[key][:2], 16) ^ 1]).hex() + data[key][2:]
        reject(bad)
    for i, line in enumerate(data["serial"]):
        if line.startswith("bridge-") or "] root on " in line or "] NetBSD 11.1 (" in line:
            bad = deepcopy(data)
            del bad["serial"][i]
            reject(bad)
    if data["frame"]:
        bad = deepcopy(data)
        frame = bytearray(gzip.decompress(base64.b64decode(data["frame"])))
        frame[104] ^= 1
        bad["frame"] = base64.b64encode(gzip.compress(frame)).decode()
        reject(bad)
    if "peer" in data:
        for part in ("packets", "client"):
            for i in range(len(data["peer"][part])):
                bad = deepcopy(data)
                if part == "client":
                    if bad["peer"][part][i] == "start bridge":
                        continue
                    del bad["peer"][part][i]
                else:
                    row = bad["peer"][part][i]
                    row[3] = row[3][:-2] + f"{int(row[3][-2:],16)^1:02x}"
                reject(bad)
        bad = deepcopy(data)
        bad["peer"]["packets"][-1][0] = -1
        reject(bad)
        for index in (205, 259, 260, 291):
            bad = deepcopy(data)
            block = bytearray.fromhex(bad["sector"])
            block[index] ^= 1
            bad["sector"] = block.hex()
            reject(bad)
        for i in (0, 1):
            bad = deepcopy(data)
            frames = bad["peer"]["packets"]
            extra = frames[i].copy()
            extra[0] = frames[-1][0]
            frames.append(extra)
            reject(bad)
        bad = deepcopy(data)
        del bad["peer"]
        reject(bad)
    return f"rejected {count} altered captures"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+", type=Path)
    for path in parser.parse_args().files:
        case = json.loads(path.read_text())
        print(path, verify(case), controls(case))
