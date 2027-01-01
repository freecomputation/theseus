"""Run the one-shot startup gate in an isolated two-CPU guest."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from autonomous.standalone import run, verify
from retirecpu.run import build

MODES = ("normal", "missing", "late")


def trial(mode, initial):
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        (root/"startup").write_text(str(MODES.index(mode)))
        build(root, initial, False, False, rejoin=True, autonomous=True)
        data = run(root, initial, False)
        print(verify(data, startup=mode))
        return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("output", type=Path)
    parser.add_argument("--initial", type=int, default=1000)
    args = parser.parse_args()
    if args.output.exists() or not 1000 <= args.initial <= 4096:
        parser.error("choose a new path and an initial value in 1000..4096")
    capture = trial(args.mode, args.initial)
    with args.output.open("x") as stream:
        json.dump(capture, stream, indent=2)
        stream.write("\n")
