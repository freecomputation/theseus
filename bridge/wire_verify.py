"""Compare one established TCP stream against independently computed CCM reports."""
from hashlib import sha256
import re
import struct
from zlib import crc32

from flight.verify import checked_packet, MASK
from .run import check

ROLES = {"bridge": ("linux", "theseus", "netbsd"), "retirecpu": ("linux", "theseus")}


def traffic(frames, port, client, server):
    streams = {"c": b"".join(client), "s": b"".join(server)}
    check(3 <= len(frames) <= 1024, "packet count")
    origins = {}
    received = dict(c=0, s=0)
    acknowledged = received.copy()
    completed_at = []
    previous = 0
    for i, (us, side, action, packet) in enumerate(frames):
        check(type(us) is int and side in streams and action == "pass" and previous <= us, "packet event")
        previous = us
        flags, seq, ack, payload = checked_packet(packet, side, port)
        if i < 2:
            check((side, flags) == (("c", 2), ("s", 18))[i] and not payload, "handshake")
            check(ack == (origins["c"] if i else 0), "initial ack")
            origins[side] = (seq + 1) & MASK
            continue
        check(flags in (16, 24), "unexpected connection flags")
        other = "s" if side == "c" else "c"
        start = (seq - origins[side]) & MASK
        end = start + len(payload)
        confirms = (ack - origins[other]) & MASK
        check(acknowledged[other] <= confirms <= received[other], "acknowledgment")
        acknowledged[other] = confirms
        check(start <= received[side] and end <= len(streams[side]), "tcp gap")
        check(streams[side][start:end] == payload, "packet content")
        if end > received[side]:
            # The next record must be a response to a complete challenge
            # or report. Repeated bytes cannot advance application progress.
            rows = server if side == "s" else client
            row = next(j for j in range(len(rows)) if end <= sum(map(len, rows[:j+1])))
            required = client[:row+1] if side == "s" else server[:row]
            check(confirms == sum(map(len, required)), "reply before request")
            if side == "s" and end == sum(map(len, server[:row+1])):
                completed_at.append(us)
            received[side] = end
    check(received == acknowledged == {s: len(b) for s, b in streams.items()},
          "incomplete acknowledged stream")
    check(len(completed_at) == len(server), "missing report completion")
    return origins, [b-a for a, b in zip(completed_at, completed_at[1:])]


def verify_stream(peer, states, *, mode="bridge"):
    roles = ROLES[mode]
    rounds = len(roles)
    check(len(states) == rounds, "wrong number of snapshots")
    lines = list(peer["client"])
    if lines[1:2] == [f"start {mode}"]:
        del lines[1]
    check(len(lines) == 2*rounds+5 and lines[0] == "witness-ready", "peer length")
    match = re.fullmatch(r"witness-connected 192\.0\.2\.2:(\d+) 192\.0\.2\.1:9070", lines[1])
    check(match and 0 < int(match[1]) <= 65535, "connection")
    port = int(match[1])
    check(lines[-2:] == ["witness-wire syn=1 synack=1 rst=0 fin=0", f"witness-pass {rounds}"],
          "close or reconnect")
    requests, reports, tokens = [], [], []
    previous = bytes(32)
    for i in range(rounds+1):
        label = "hello" if i == 0 else f"ack {i}"
        m = re.fullmatch(rf"witness-tx {label} ([0-9a-f]{{32}})", lines[2+2*i])
        check(m and m[1] not in tokens, "challenge")
        tokens.append(m[1])
        requests.append(f"{label} {m[1]}\n".encode())
        if i < rounds:
            previous = sha256(b"BRIDGET1"+previous+states[i]+m[1].encode()).digest()
            report = f"{i+1} {roles[i]} {previous.hex()}"
            check(lines[3+2*i] == "witness-rx "+report, "unbound report")
            reports.append((report+"\n").encode())
            if i == 1:
                middle = previous
    origins, gaps = traffic(peer["packets"], port, requests, reports)
    expected = []
    for i, role in enumerate(roles,1):
        snd = (origins["s"] + sum(map(len, reports[:i]))) & MASK
        rcv = (origins["c"] + sum(map(len, requests[:i+1]))) & MASK
        block = b"WIRETCP1" + struct.pack(">HIIB", port, snd, rcv, i) + tokens[i].encode()
        block += struct.pack(">I", crc32(block))
        if i == 2:
            journal = block + middle
        expected.append(f"{mode}-wire {role} {block.hex()}")
    return expected, journal, port, gaps
