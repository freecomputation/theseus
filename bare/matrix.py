"""Boot one pinned BIOS CD under three TCG CPU models."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from .run import check, digest, observe, verify


CPUS = ("core2duo-v1", "SandyBridge-v1", "max")
REFERENCE = Path(__file__).with_name("results")
BUILD = dict(STANDALONE="1", EXPERIMENT="1", INJECT="1", HOLD="0",
             NATIVE="1", FLIGHT="0", PAYLOAD="0")


def reference():
    return ((REFERENCE/"host.log").read_bytes(), (REFERENCE/"vga.txt").read_bytes(),
            json.loads((REFERENCE/"trial.json").read_text()))


def trial(cpu, image, baseline):
    print("booting", cpu, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        # Rebuild comparison bytes only. The boot medium never comes from this build.
        subprocess.run(["sh", "host/build.sh", root], env={**os.environ, **BUILD}, check=True)
        manifest = b"".join(bytes.fromhex(h) for h in baseline["images"])
        check((root/"manifest").read_bytes()==manifest, "local kernel build differs from reference")
        (root/"boot.iso").write_bytes(image)
        log, vga, meta = observe(root, cpu)
    for key in ("iso", "images", "roots", "elf", "output"):
        check(meta[key]==baseline[key], f"{cpu} {key} mismatch")
    return dict(cpu=cpu, log=digest(log.encode()), vga=digest((vga.rstrip()+"\n").encode()),
                output=meta["output"], prefix=meta["prefix"], sample=meta["sample"],
                status=meta["status"], events=meta["events"])


def run(iso):
    image = iso.read_bytes()
    _, _, baseline = reference()
    check(digest(image)==baseline["iso"], "ISO differs from reference")
    qemu = os.environ.get("QEMU", "qemu-system-x86_64")
    version = subprocess.check_output([qemu, "--version"], text=True).splitlines()[0]
    return dict(qemu=version, machine="pc", accelerator="tcg", iso=digest(image),
                trials=[trial(cpu, image, baseline) for cpu in CPUS])


def replay(record):
    log, vga, baseline = reference()
    check(record["machine"]=="pc" and record["accelerator"]=="tcg" and
          record["qemu"].startswith("QEMU emulator version "), "emulator")
    check(record["iso"]==baseline["iso"], "wrong ISO")
    check(tuple(t["cpu"] for t in record["trials"])==CPUS, "incomplete CPU matrix")
    for t in record["trials"]:
        check(t["log"]==digest(log) and t["vga"]==digest(vga) and
              t["output"]==baseline["output"], f'{t["cpu"]} result mismatch')
        meta = {**baseline, **{k:t[k] for k in ("prefix","sample","status","events")}}
        verify(log.decode(), vga.decode(), meta)
    print("matching transcript, VGA and output across", ", ".join(CPUS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--iso", type=Path, help="boot the BIOS image identified in bare/results/trial.json")
    mode.add_argument("--check", type=Path, help="verify a recorded matrix offline")
    parser.add_argument("--save", type=Path, help="new JSON file for the live run")
    args = parser.parse_args()
    if args.check:
        if args.save:
            parser.error("--save requires --iso")
        replay(json.loads(args.check.read_text()))
    else:
        if args.save and args.save.exists():
            parser.error("--save needs a new file")
        record = run(args.iso)
        replay(record)
        data = json.dumps(record, indent=2)+"\n"
        if args.save:
            with args.save.open("x") as fp:
                fp.write(data)
        else:
            print(data, end="")
