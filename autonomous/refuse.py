"""Omit or damage the Linux release record in two standalone QEMU trials."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

from bridge.run import check, program
from bridge.verify import snapshots
from .standalone import launch_options, run


FAILURES = {
    "omit": "retirecpu-fail missing release",
    "wrong-digest": "retirecpu-fail release digest",
}


def verify(data, key):
    check(set(data) == {"initial", "native", "nonce", "args", "timeline"}, "capture fields")
    check(key in FAILURES and data["initial"] == 1000 and data["native"] is False,
          "expected a ccm-only refusal")
    launch_options(data["args"], False)
    check(re.fullmatch("[0-9a-f]{32}", data["nonce"]), "trial identity")
    state = next(snapshots(1000, bytes.fromhex(data["nonce"])))
    # The seal covers bytes 8..479. The native and network fields are zero.
    digest = bytearray(sha256((state + program(1000)).ljust(472, b"\0")).digest())
    expected = ["retirecpu-state linux " + state.hex()]
    if key == "wrong-digest":
        digest[0] ^= 1
        expected.append("autonomous-release " + digest.hex())
    expected.append("retirecpu-halt linux")

    timeline = data["timeline"]
    events = []
    last = 0
    for us, owner, line in timeline:
        check(type(us) is int and us >= last and owner in ("linux", "theseus"), "timeline")
        last = us
        events.append((owner, line))
    # A refusal may precede the kernel's final printk. Both channels must
    # stop at the expected messages, with no adoption, startup or result.
    linux = [line for owner, line in events if owner == "linux"]
    theseus = [line for owner, line in events if owner == "theseus"]
    check(len(linux) == len(expected)+2 and linux[1:-1] == expected, "linux checkpoint or release")
    check(re.fullmatch(r"retirecpu-release linux [0-9]\S+", linux[0]) and
          re.fullmatch(r"\[ *\d+\.\d{6}\] reboot: System halted", linux[-1]), "linux boot or halt")
    check(theseus == ["retirecpu-ready theseus 4261412864", FAILURES[key]], "unexpected receiver output")
    trigger = expected[-1] if key == "omit" else expected[-2]
    check(events[0][0] == "theseus" and
          events.index(("linux", trigger)) < events.index(("theseus", FAILURES[key])),
          "unexpected refusal order")
    return f"{key} verified   {FAILURES[key]}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--save", type=Path, help="new directory for two live trials")
    mode.add_argument("--check", type=Path, help="replay both saved trials")
    args = parser.parse_args()
    if args.save:
        from retirecpu.run import build
        args.save.mkdir(parents=True, exist_ok=False)
    else:
        check({p.stem for p in args.check.glob("*.json")} == set(FAILURES), "refusal capture set")
    nonces = set()
    for key, failure in FAILURES.items():
        path = (args.save or args.check) / (key + ".json")
        if args.save:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                build(root, 1000, False, False, rejoin=True, autonomous=True, signal=key)
                data = run(root, 1000, False, expected_failure=failure)
        else:
            data = json.loads(path.read_text())
        print(verify(data, key))
        check(data["nonce"] not in nonces, "reused trial")
        nonces.add(data["nonce"])
        if args.save:
            with path.open("x") as out:
                json.dump(data, out, indent=2)
                out.write("\n")


if __name__ == "__main__":
    main()
