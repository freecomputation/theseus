"""Replay the expected owner and check that conflicting evidence fails."""
from copy import deepcopy
import json
from pathlib import Path
import sys

from autonomous.standalone import verify
from bridge.run import check
from .run import MODES


def rejected(data, mode):
    try:
        verify(data, startup=mode)
    except ValueError:
        return
    raise AssertionError("accepted an altered " + mode + " capture")


def replay(folder):
    nonces = set()
    for mode in MODES:
        data = json.loads((folder/(mode+".json")).read_text())
        result = verify(data, startup=mode)
        check(data["nonce"] not in nonces, "reused trial")
        nonces.add(data["nonce"])
        events = data["timeline"]
        for other in MODES:
            if other != mode:
                rejected(data, other)
        for i in range(len(events)):
            for count in (0, 2):
                altered = events[:i] + [events[i]]*count + events[i+1:]
                rejected(dict(data, timeline=altered), mode)
        for prefix in ("autonomous-active ", "autonomous-finished ", "retirecpu-pass "):
            changed = deepcopy(data)
            row = next(r for r in changed["timeline"] if r[2].startswith(prefix))
            row[2] = row[2][:-1] + ("1" if row[2][-1] == "0" else "0")
            rejected(changed, mode)
        print(mode, result, 2*len(events)+5, "alterations rejected")


if __name__ == "__main__":
    replay(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name("results"))
