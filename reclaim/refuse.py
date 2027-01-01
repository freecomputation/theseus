"""Check that the standalone receiver reports a dirty page before further dispatch."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

from autonomous.archive import console_controls
from autonomous.standalone import launch_options, run
from bridge.run import check, program
from bridge.verify import snapshots


FAILURE = "retirecpu-fail dirty page"


def verify(data, *, failure=FAILURE, before_active=False):
    """Check the console transcript. This standalone trial has no RAM observer."""
    check(set(data) == {"initial", "native", "nonce", "args", "timeline"}, "capture fields")
    check(type(data["initial"]) is int and data["initial"] == 1000 and data["native"] is False,
          "expected the ccm-only refusal")
    launch_options(data["args"], False)
    check(re.fullmatch("[0-9a-f]{32}", data["nonce"]), "trial identity")
    first, middle, _ = snapshots(1000, bytes.fromhex(data["nonce"]))
    seal = sha256((first + program(1000)).ljust(472, b"\0")).hexdigest()
    events = []
    last = 0
    for us, owner, line in data["timeline"]:
        check(type(us) is int and us >= last, "console clock")
        last = us
        events.append((owner, line))
    check(len(events) == (11 if before_active else 13), "expected a single refusal and no later result")
    release, halted = events[1][1], events[5][1]
    check(re.fullmatch(r"retirecpu-release linux [0-9][a-zA-Z0-9.+_-]+", release) and
          re.fullmatch(r"\[ *[0-9]+\.[0-9]{6}\] reboot: System halted", halted), "linux boot or halt")
    check(events == [
        ("theseus", "retirecpu-ready theseus 4261412864"),
        ("linux", release),
        ("linux", "retirecpu-state linux " + first.hex()),
        ("linux", "autonomous-release " + seal),
        ("linux", "retirecpu-halt linux"),
        ("linux", halted),
        ("theseus", "autonomous-halt " + seal),
        ("theseus", "retirecpu-adopt theseus"),
        ("theseus", "retirecpu-state theseus " + middle.hex()),
        ("theseus", "autonomous-staged 0"),
        *([] if before_active else [("theseus", "autonomous-active 1"),
        ("theseus", "reclaim-start 65280")]),
        ("theseus", failure),
    ], "checkpoint, processor order or refusal")
    return "console verified   ccm 777 -> 1554   " + failure


def controls(data):
    count = console_controls(data, verify)
    lines = data["timeline"]
    nonce = f'{int(data["nonce"], 16) ^ 1:032x}'
    changes = [
        dict(data, nonce=nonce),
        dict(data, timeline=lines + [[lines[-1][0], "theseus", "retirecpu-pass steps=4003 sum=500500"]]),
    ]
    for i, field, value in [(3, 2, "autonomous-release " + "00"*32),
                            (9, 0, -1), (10, 2, "autonomous-active 0"),
                            (11, 2, "reclaim-start 65279"), (12, 1, "linux"),
                            (12, 2, "retirecpu-fail dirty pages")]:
        rows = [row[:] for row in lines]
        rows[i][field] = value
        changes.append(dict(data, timeline=rows))
    for bad in changes:
        try:
            verify(bad)
        except ValueError:
            continue
        raise AssertionError("accepted altered refusal")
    return count + len(changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save", type=Path, help="new JSON capture")
    mode.add_argument("--check", type=Path, help="replay a saved capture")
    args = parser.parse_args()
    if args.save:
        from retirecpu.run import build
        check(not args.save.exists(), "choose a new result path")
        args.save.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            build(root, 1000, False, False, rejoin=True, autonomous=True, reclaim="dirty")
            data = run(root, 1000, False, expected_failure=FAILURE)
    else:
        data = json.loads(args.check.read_text())
    print(verify(data), f"  rejected {controls(data)} altered records")
    if args.save:
        with args.save.open("x") as out:
            json.dump(data, out, indent=2)
            out.write("\n")


if __name__ == "__main__":
    main()
