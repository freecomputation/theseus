"""Offline validation from the repo alone. Never run code from a capture."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from .verify import check, inspect, DISK, BLOCK, PAGE


def boot_events(server, names, warm):
    # Warm runs boot both images once before work. Cold runs must boot the
    # selected image between the previous handoff and the next ready line.
    releases = {}
    observed = []
    events = []
    for line in server.splitlines():
        # GRUB may echo the Linux selection immediately before uname.
        linux = re.fullmatch(r"l?Linux ([0-9]\S*)", line)
        netbsd = re.match(r"(?:\[[^]]+\]\s+)?NetBSD ([0-9]\S*) \(", line)
        if linux or netbsd:
            name = "linux" if linux else "netbsd"
            version = (linux or netbsd)[1]
            check(releases.setdefault(name, version) == version, "kernel changed")
            observed.append("banner " + name)
        elif line.startswith(("theseus-boot ", "csm-standby ")):
            observed.append(line)
        elif line.startswith("relay-"):
            events.append(line)
            observed.append(line.split()[0])

    expected = []
    if warm:
        for name in ("linux", "netbsd"):
            expected.extend(("banner " + name, "csm-standby " + name))
    for name in names:
        if not warm:
            expected.extend(("theseus-boot " + name, "banner " + name))
        expected.extend(("relay-ready", "relay-commit", "relay-next"))
    check(observed == expected, "unexpected boot or handoff sequence")
    return events, releases


def transcript(server, client, first, warm, raw=None):
    check(type(first) is int and first in (0, 1) and type(warm) is bool, "trial mode")
    names = [("linux","netbsd")[(first+g)%2] for g in range(6)]
    check("relay-error" not in server and "theseus-error" not in server
          and "witness-error" not in client, "trial error")
    events, releases = boot_events(server, names, warm)
    if raw is not None:
        check(len(raw) == DISK, "journal length")
        start = 1 << 20
        initial = sha256(raw[start:start+PAGE]).hexdigest()
    lines = [s for s in client.splitlines() if s.startswith("witness-")]
    check(len(lines)==17 and lines[0]=="witness-ready","witness line count")
    match = re.fullmatch(r"witness-connected 192\.0\.2\.2:(\d+) 192\.0\.2\.1:9070",lines[1])
    check(match,"connection")
    port = int(match[1])
    check(lines[2].startswith("witness-tx hello "),"missing hello")
    challenges = [lines[2].removeprefix("witness-tx hello ")]
    digests = []
    for i,name in enumerate(names):
        g = i+1
        rx,tx = lines[3+2*i:5+2*i]
        report = rx.removeprefix(f"witness-rx {g} {name} ")
        check(report!=rx,"wrong peer report")
        ready,commit,nxt = events[3*i:3*g]
        parts = ready.split()
        check(len(parts)==5 and parts[:3]==["relay-ready",str(i),name],"wrong owner")
        check(parts[3] == releases[name], "kernel release")
        check(re.fullmatch("[0-9a-f]{64}", parts[4]), "bad parent digest")
        if i:
            check(parts[4]==digests[-1],"parent mismatch")
        elif raw is not None:
            check(parts[4] == initial, "initial parent mismatch")
        check(commit==f"relay-commit {g} {name} {report}","commit mismatch")
        target = names[g] if g<6 else "done"
        check(nxt==f"relay-next {g} {target}","successor mismatch")
        digests.append(report)
        challenge = tx.removeprefix(f"witness-tx ack {g} ")
        check(challenge!=tx,"missing ack")
        challenges.append(challenge)
    check(re.fullmatch(r"witness-wire syn=[1-9]\d* synack=[1-9]\d* rst=0 fin=0",lines[-2])
          and lines[-1]=="witness-pass 6","wire check")
    return challenges,digests,port


def save(root, dest, first, warm):
    dest.mkdir(parents=True,exist_ok=False)
    data = {"first":first,"warm":warm}
    for name in ("server","client"):
        log = (root/name).read_text(errors="replace")
        (dest/(name+".log")).write_text(log)
    # The native buffers only contain the random fixture and guest runtime
    # state. Do not include root disks, system snapshots or any executables.
    raw = (root/"disk").read_bytes()
    (dest/"journal.gz").write_bytes(gzip.compress(raw,mtime=0))
    data["disk_sha256"] = sha256(raw).hexdigest()
    data["seed_sha256"] = sha256((root/"seed").read_bytes()).hexdigest()
    (dest/"case.json").write_text(json.dumps(data,indent=2)+"\n")


def replay(path, controls=False):
    from .verify import portable_states
    meta = json.loads((path/"case.json").read_text())
    server,client = [(path/(name+".log")).read_text() for name in ("server","client")]
    first,warm = meta["first"],meta["warm"]
    with gzip.open(path/"journal.gz") as f:
        raw = f.read(DISK+1)
    check(sha256(raw).hexdigest()==meta["disk_sha256"],"journal hash")
    challenges,digests,port = transcript(server,client,first,warm,raw=raw)
    seed = b"".join(raw[i:i+BLOCK] for i in ((g<<20)+(800<<10) for g in range(1,7)))
    check(sha256(seed).hexdigest()==meta["seed_sha256"],"seed hash")
    args = (raw,seed,portable_states(),first,challenges,digests,port)
    out,client_port,receipt = inspect(*args)
    if controls:
        from .verify_test import reject_changes
        reject_changes(*args)
    print(path, "verified, cksum",out,"port",client_port,"tip",receipt)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths",type=Path,nargs="+")
    parser.add_argument("--controls", action="store_true", help="reject altered journal and peer records")
    args = parser.parse_args()
    for path in args.paths:
        replay(path, controls=args.controls)
