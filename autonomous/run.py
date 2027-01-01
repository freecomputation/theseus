"""Build, observe and verify guest-coordinated CPU reuse with a Linux TCP peer."""
import argparse
import json
from pathlib import Path
import tempfile

from bridge.run import check
from retirecpu.run import build, run
from retirecpu.display import conclusions
from .verify import controls, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial",type=int,default=1000)
    parser.add_argument("--retry",action="store_true",help="flip one bit in the first staged copy")
    parser.add_argument("-o","--save",type=Path,required=True)
    args = parser.parse_args()
    args.save.parent.mkdir(parents=True,exist_ok=True)
    check(not args.save.exists(), "choose a new result path")
    print("building server and linux tcp peer   qmp observation only",flush=True)
    if args.retry:
        print("test     flip bit 0 of byte 103 in the first copy at step 1554",flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp).resolve()
        build(d,args.initial,True,True,rejoin=True,autonomous=True,
              signal="retry" if args.retry else "normal")
        data = run(d,args.initial)
    verify(data)
    for line in list(conclusions(data))[:-1]:
        print(line,flush=True)
    count = controls(data)
    with args.save.open("x") as f:
        json.dump(data,f,indent=2)
        f.write("\n")
    print(f"verify   cpu 1 reused   vm resets=0   rejected {count} altered captures")


if __name__ == "__main__":
    main()
