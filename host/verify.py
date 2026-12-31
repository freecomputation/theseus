"""Check a host capture without booting a VM or executing captured code."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from relay.verify import check, portable_states, Mismatch


def verify(data):
    images, events = data["images"], data["events"]
    check(len(images) == 2 and len(set(images)) == 2 and
          all(re.fullmatch("[0-9a-f]{64}", h) for h in images), "image hashes")
    roots = data["roots"]
    check(len(roots) == 2 and len(set(roots)) == 2 and
          all(re.fullmatch("[0-9a-f]{64}", h) for h in roots), "root hashes")
    last = -1
    streams = {"host": [], "linux": [], "qmp": []}
    for us, source, line in events:
        check(type(us) is int and us >= last and source in streams, "timestamp or source")
        last = us
        streams[source].append(line)
    host, client, monitor = (streams[k] for k in ("host","linux","qmp"))
    # The serial terminal can echo the start command. Order the two logs
    # separately because the observer reads the two UARTs in batches.
    if client[1:2] == ["start host"]:
        del client[1]
    check(len(client) == 17 and client[0] == "witness-ready", "unexpected client transcript")
    check(len(monitor) == 7, "sample count")
    conn = re.fullmatch(r"witness-connected 192\.0\.2\.2:(\d+) 192\.0\.2\.1:9070", client[1])
    check(conn and 0 < int(conn[1]) <= 65535, "peer address")
    port = int(conn[1])
    states = portable_states()
    prev, acc = bytes(32), 0x811c9dc5
    expected, challenges = [], set()
    for g in range(1, 7):
        r = (g-1) % 2
        name = ("alpha", "beta")[r]
        base = (2 + 2*r) << 20
        other = (6 << 20) - base
        expected.append(f"kernel {name} base {base} sha256 {images[r]}")
        expected.append("host-ready" if g == 1 else f"retired {other} bytes 131072")
        order = "10" if r else "01"
        expected.append(f"init {name} order {order} root {roots[r]}")
        request = client[g*2]
        prefix = "hello" if g == 1 else f"ack {g-1}"
        m = re.fullmatch(f"witness-tx {prefix} ([0-9a-f]{{32}})", request)
        check(m and m[1] not in challenges, "challenge")
        challenges.add(m[1])
        payload = m[1].encode()
        for c in payload:
            acc = (acc ^ c) * 16777619 & 0xffffffff
        steps = struct.unpack_from(">Q", states[g], 56)[0]
        expected.extend([f"tasks ring3 step {steps} stream {acc} port {port}", "ccm "+states[g].hex()])
        prev = sha256(b"THOST002" + struct.pack(">I",g) + prev + bytes.fromhex(images[r])
                      + states[g] + payload + struct.pack(">I",acc) + bytes.fromhex(roots[r])).digest()
        report = f"{g} {name} {prev.hex()}"
        check(client[2*g+1] == "witness-rx "+report, "receipt mismatch")
        expected.extend(["ack "+report, "host-complete" if g == 6 else f"jump {other}"])
        match = re.fullmatch(rf"sample {g} pc=([0-9a-f]{{8}}) cpl=0 cr0=([0-9a-f]{{8}}) "
                             r"cr3=([0-9a-f]{8}) active=match init=match other=zero", monitor[g-1])
        check(match, "sample format or memory mismatch")
        pc, cr0, cr3 = (int(v,16) for v in match.groups())
        check(base <= pc < base+65536 and cr0 & 1 and cr0 >> 31 == r, "wrong CPU mode or PC")
        check((base <= cr3 < base+65536 and cr3 % 4096 == 0) if r else cr3 == 0, "page table")
    check(expected == host, "unexpected host transcript")
    # The observer samples synchronously after each ack and before it reads
    # the next serial line. No cross-VM timing assumptions are necessary.
    order = [line.split()[0] for _,source,line in events if source != "linux"]
    wanted = [word for s in expected for word in (["ack","sample"] if s.startswith("ack ")
                                                   else [s.split()[0]])] + ["status"]
    check(order == wanted and monitor[-1] == "status running resets=0 stops=0", "monitor sequence")
    final = re.fullmatch(r"witness-tx ack 6 ([0-9a-f]{32})", client[14])
    check(final and final[1] not in challenges, "final response")
    check(client[-2:] == ["witness-wire syn=1 synack=1 rst=0 fin=0", "witness-pass 6"], "wire")
    return f"verified 5 handoffs, 6 samples, 4003 ccm steps, stream {acc}, tcp port {port}"


def controls(data):
    from copy import deepcopy
    # Alter one field at a time. A saved capture is consistency evidence,
    # never a substitute for observing the memory reads during a fresh run.
    changes = [
        ("init alpha", "order 01", "order 10"), ("init beta", "root ", "root 0"),
        ("sample 2", "init=match", "init=changed"),
        ("kernel beta", "beta", "alpha"), ("retired ", "131072", "0"),
        ("tasks ", "port ", "port 9"), ("tasks ", "stream ", "stream 0"),
        ("ccm ", "5443", "0043"), ("jump ", "4194304", "2097152"),
        ("sample 1", "cpl=0", "cpl=3"), ("sample 2", "cr3=004", "cr3=000"),
        ("sample 3", "pc=002", "pc=004"), ("sample 4", "other=zero", "other=dirty"),
        ("sample 5", "active=match", "active=changed"), ("sample 6", "cr0=8", "cr0=0"),
        ("witness-tx hello", "hello ", "hello 0"), ("witness-rx 3", "alpha ", "alpha 0"),
        ("witness-wire", "rst=0", "rst=1"), ("witness-wire", "syn=1", "syn=2"),
        ("status", "resets=0", "resets=1"), ("status", "stops=0", "stops=1")
    ]
    for prefix, old, new in changes:
        bad = deepcopy(data)
        event = next(e for e in bad["events"] if e[2].startswith(prefix))
        check(old in event[2], "bad control "+prefix)
        event[2] = event[2].replace(old, new, 1)
        try:
            verify(bad)
        except Mismatch:
            continue
        raise AssertionError("accepted change to "+prefix)
    return f"rejected {len(changes)} altered captures"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("capture", type=Path)
    data = json.loads(parser.parse_args().capture.read_text())
    print(verify(data))
    print(controls(data))
