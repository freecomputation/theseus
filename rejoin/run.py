"""Observe Linux retirement, the AP restart and the same computation returning to it."""
import argparse
import json
from pathlib import Path
import tempfile

from bridge.run import check
from retirecpu.run import build, run
from retirecpu.display import conclusions
from .verify import controls, verify


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--initial", type=int, default=1000)
    p.add_argument("--ccm-only", action="store_true", help="omit cksum and the TCP peer")
    p.add_argument("-o", "--save", type=Path, required=True)
    args = p.parse_args()
    args.save.parent.mkdir(parents=True, exist_ok=True)
    check(not args.save.exists(), "choose a new result path")
    print("building two-cpu server   cpu 0 theseus   cpu 1 linux", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        full = not args.ccm_only
        build(root, args.initial, full, full, rejoin=True)
        data = run(root, args.initial)
    verify(data)
    for line in conclusions(data):
        if not line.endswith("handoff passed"):
            print(line, flush=True)
    count = controls(data)
    with args.save.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print(f"verify   cpu 1 reused   vm resets=0   rejected {count} altered captures")


if __name__ == "__main__":
    main()
