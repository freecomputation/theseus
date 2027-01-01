"""Offline checks for Linux retirement and reuse of the same application CPU."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import struct

from bridge.run import check
from bridge.verify import snapshots
from flight.run import parts
from relay.verify import Mismatch
from retirecpu.boot import CORE
from retirecpu.verify import verify as verify_handoff


# rejoin/boot.S, second through second_end. Pin all bytes including the
# far jump, protected-mode stack, destination, GDT and descriptor pointer.
VECTOR = (
    "fafc2e660f011652000f20c06683c8010f22c066ea1b9000000800b810000000"
    "8ed88ed08ec08ee08ee8bc00000812b800000012ffe08d742600000000000000"
    "0000ffff0000009bcf00ffff00000093cf0017003a900000"
)
EVENTS = ["rejoin-wait 0", "rejoin-staged 0", "rejoin-active 1", "rejoin-finished 1"]
STAGES = ("running", "parked", "staged", "active", "finished")


def identities(maps):
    before, after = maps
    check(before == after and len(before) == 2, "changed CPU map")
    for index, (cpu, path, tid) in enumerate(before):
        check(type(cpu) is int and cpu == index and path.startswith("/machine/")
              and type(tid) is int and tid > 0, "CPU identity")
    check(before[0][1] != before[1][1] and before[0][2] != before[1][2], "aliased CPUs")


def registers(samples):
    for stage in STAGES:
        pair = samples[stage][1]
        check(len(pair) == 2, "expected two CPU samples")
        for i, cpu in enumerate(pair):
            linux = i == 1 and stage in ("running", "parked", "staged")
            halted = stage == "finished" or (stage == "active" and i == 0) or (
                linux and stage != "running")
            check(all(type(v) is int for v in cpu.values()) and cpu["CPL"] == 0
                  and cpu["HLT"] == int(halted), "unexpected CPU state")
            if linux:
                check("EIP" not in cpu and 0xffffffff80000000 <= cpu["RIP"] < 1<<64
                      and cpu["CR0"] & (1<<31) and cpu["CR3"] > 0, "Linux execution")
                check(not halted or not cpu["RFL"] & 512, "halted Linux with interrupts enabled")
            else:
                check("RIP" not in cpu and CORE <= cpu["EIP"] < CORE+65536
                      and cpu["CR0"] & 1 and not cpu["CR0"] & (1<<31)
                      and cpu["CR3"] == 0 and not cpu["EFL"] & 512, "theseus execution")
    check(samples["parked"][1][1] == samples["staged"][1][1], "Linux moved before restart")
    check(samples["active"][1][0] == samples["finished"][1][0], "CPU 0 moved after handoff")


def wire_clock(data, release, *, section="rejoin"):
    # The shared verifier has already checked the entire TCP exchange and
    # rebuilt both WIRETCP1 records. Anchor the packet clock at peer.begin().
    offset = data[section]["wire_us"]
    if not data["tcp"]:
        check(offset is None, "unexpected wire clock")
        return
    ready, first, second = [us for us, _, line in data["timeline"]
                            if line.startswith(("retirecpu-tcp ready", "retirecpu-wire "))]
    check(type(offset) is int and ready <= offset <= first, "wire origin")
    # snd.nxt and rcv.nxt at Linux retirement separate the two exchanges
    # even with retransmissions, split records or a 32-bit sequence wrap.
    snd, rcv = struct.unpack_from(">II", bytes.fromhex(data["header"]), 205+10)
    boundary = {"s": snd, "c": rcv}
    for us, side, _, raw in data["peer"]["packets"]:
        stamp = offset+us
        flags, seq, ack, payload = parts(bytes.fromhex(raw))
        if not payload:
            check(stamp <= first or release < stamp <= data["samples"]["finished"][0],
                  "control packet during retirement")
            continue
        delta = (seq - boundary[side]) & 0xffffffff
        if delta >= 1<<31:
            check(delta+len(payload) <= 1<<32 and stamp <= first, "late Linux payload")
        else:
            # UART and debugcon are sampled independently. The last state
            # log may be observed after a report has already hit the link.
            check(release < stamp <= second, "payload outside CPU 1 work window")


def processors(data, halt, adopt):
    extra = data["rejoin"]
    samples = data["samples"]
    check(data["status"] == "running" and data["qmp_events"] == [], "machine event")
    identities(extra["maps"])
    registers(samples)
    check(samples["handoff"][1] == data["header"], "mailbox changed after halt")
    check(extra["vector"] == VECTOR, "CPU 1 startup vector")
    _, middle, final = snapshots(data["initial"], bytes.fromhex(data["nonce"]))
    check(extra["middle"] == middle.hex() and extra["final"] == final.hex(),
          "saved CCM state")
    check([line for _, line in extra["events"]] == EVENTS, "CPU event order")
    check([grant for _, grant in extra["grants"]] == ["A", "B", "C"], "grant order")
    check(set(samples) == set(STAGES) | {"handoff"}, "sample set")
    for row in list(samples.values()) + extra["events"] + extra["grants"]:
        check(len(row) == 2 and type(row[0]) is int and row[0] >= 0, "sample clock")
    running, parked, staged, active, finished = (samples[k][0] for k in STAGES)
    wait, stage, work, done = (t for t, _ in extra["events"])
    a, b, c = (t for t, _ in extra["grants"])
    timeline = data["timeline"]
    mid, end = [t for t, _, line in timeline if line.startswith("retirecpu-state theseus ")]
    check(timeline[0][0] < running < timeline[1][0] and running < wait <= a and
          halt <= parked <= samples["handoff"][0] <= a < adopt, "retirement order")
    check(adopt <= mid <= stage <= staged <= b < work <= active <= c < end,
          "CPU handoff order")
    check(end <= timeline[-2][0] <= done <= timeline[-1][0] < finished, "completion order")
    wire_clock(data, c)


def verify(data):
    check(not data["reject"], "expected a completed rejoin")
    summary = verify_handoff(data, processor_check=processors)
    return "CPU 1 Linux halt -> theseus, CPU 0 parked, " + summary


def controls(data):
    count = 0

    def alter(path, replacement):
        nonlocal count
        bad = deepcopy(data)
        field = bad
        for key in path[:-1]:
            field = field[key]
        field[path[-1]] = replacement
        try:
            verify(bad)
        except (ValueError, KeyError, IndexError, Mismatch):
            count += 1
            return
        raise AssertionError(f"accepted altered {path}")

    for i in range(len(data["timeline"])):
        alter(("timeline",), data["timeline"][:i] + data["timeline"][i+1:])
    extra = data["rejoin"]
    for group in ("events", "grants"):
        values = extra[group]
        for i in range(len(values)):
            alter(("rejoin", group), values[:i]+values[i+1:])
    # Preserve the labels while moving each grant to the wrong side of
    # the associated observation. Also reject a changed CPU and vector.
    for i, stage in enumerate(("handoff", "staged", "active")):
        alter(("rejoin", "grants", i, 0), data["samples"][stage][0]-1)
    for key in ("vector", "middle", "final"):
        alter(("rejoin", key), extra[key][:-2]+"00" if extra[key][-2:] != "00"
              else extra[key][:-2]+"01")
    for field in range(3):
        alter(("rejoin", "maps", 1, 1, field), extra["maps"][1][0][field])
    for event in ("RESET", "STOP"):
        alter(("qmp_events",), [event])
    alter(("samples", "handoff", 1), "00"*512)
    alter(("header",), "00"*512)
    for stage in STAGES:
        for i, cpu in enumerate(data["samples"][stage][1]):
            alter(("samples", stage, 1, i, "HLT"), cpu["HLT"] ^ 1)
    for stage, i, field, bit in (("parked",1,"RFL",512), ("staged",1,"RIP",1),
                                 ("active",1,"EIP",1<<30), ("active",1,"CR0",1<<31),
                                 ("finished",0,"EIP",1)):
        value = data["samples"][stage][1][i][field]
        alter(("samples", stage, 1, i, field), value ^ bit)
    if data["tcp"]:
        packets = data["peer"]["packets"]
        alter(("peer", "packets"), packets[:1]+packets)
        alter(("peer", "packets"), packets[:-1])
        alter(("rejoin", "wire_us"), 0)
        # Preserve checksums, bytes and packet order, but deliver all
        # successor traffic before permission to run the second CPU.
        deadline = extra["grants"][2][0] - extra["wire_us"]
        alter(("peer", "packets"), [[min(row[0], deadline), *row[1:]] for row in packets])
    if data["native"]:
        alter(("resume", "active", 0), 32768)
        alter(("frame",), "")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    for path in parser.parse_args().paths:
        case = json.loads(path.read_text())
        print(path.name, verify(case), f"({controls(case)} controls)")
