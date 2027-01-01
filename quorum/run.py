"""Exercise the restarted AP in a disposable guest."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from retirecpu.run import build, run
from autonomous.standalone import run as standalone

FAILURE = "retirecpu-fail no matching pair"

def trial(slot, initial):
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        (root/"slot").write_text(str(slot))
        full = slot != 4
        build(root, initial, full, full, rejoin=True, autonomous=True,
              reclaim="clean", signal="retry" if slot==1 else "normal")
        if full:
            return run(root, initial)
        return standalone(root, initial, False, expected_failure=FAILURE)

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("slot", type=int, choices=range(5))
    p.add_argument("output", type=Path)
    p.add_argument("--initial", type=int, default=1000)
    a = p.parse_args()
    if a.output.exists():
        p.error("choose a fresh capture path")
    result = trial(a.slot,a.initial)
    with a.output.open("x") as out:
        json.dump(result,out,indent=2)
        out.write("\n")
