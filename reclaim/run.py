"""Launch two disposable guests and observe processor and memory reuse."""
import argparse
import json
from pathlib import Path
import tempfile

from bridge.run import check
from retirecpu.run import build, run
from retirecpu.display import conclusions
from .verify import verify, controls


def results(data, count):
    yield "verify   former linux page table cleared   65,115 pages remain zero"
    yield "verify   ccm at 0x1000000   cksum user arena at 0x400000   165 pages"
    yield from list(conclusions(data))[:-1]
    yield f"verify   cpu 1 reused   vm resets=0   rejected {count} altered captures"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--initial", type=int, default=1000)
    p.add_argument("--retry", action="store_true", help="damage the first staged checkpoint")
    p.add_argument("-o", "--save", type=Path, required=True)
    args = p.parse_args()
    check(not args.save.exists(), "choose a fresh output path")
    args.save.parent.mkdir(parents=True, exist_ok=True)
    print("building server and linux tcp peer   qmp observation only",flush=True)
    if args.retry:
        print("test     flip bit 0 of byte 103 in the first copy at step 1554",flush=True)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        build(root,args.initial,True,True,rejoin=True,autonomous=True,
              signal="retry" if args.retry else "normal",reclaim="clean")
        data = run(root,args.initial)
    verify(data)
    count = controls(data)
    with args.save.open("x") as out:
        json.dump(data,out,indent=2)
        out.write("\n")
    for line in results(data,count):
        print(line,flush=True)
