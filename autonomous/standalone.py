"""Run the two-CPU guest without QMP or a peer. Replay only what the consoles showed."""
import argparse
from hashlib import sha256
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from bridge.run import check, source, program
from bridge.verify import snapshots


def launch_options(args, native):
    """Check the recorded QEMU arguments as well as the actual launch."""
    check(len(args) % 2 == 1 and args.count("-no-reboot") == 1, "expected -no-reboot")
    pairs = [arg for arg in args if arg != "-no-reboot"]
    options = list(zip(pairs[::2], pairs[1::2]))
    allowed = {"-machine", "-cpu", "-m", "-kernel", "-object", "-device", "-chardev",
               "-debugcon", "-serial", "-accel", "-smp", "-display", "-nic", "-monitor"}
    check(all(key in allowed for key, value in options), "unexpected QEMU option")
    for key, value in (("-machine", "pc"), ("-accel", "tcg"), ("-nic", "none"),
                       ("-display", "none"), ("-monitor", "none"),
                       ("-smp", "2,sockets=1,cores=2,threads=1")):
        check([v for k, v in options if k == key] == [value], key)
    check([v for k, v in options if k == "-serial"] == ["chardev:console", "null"],
          "expected console and disconnected COM2")
    check([v for k, v in options if k == "-chardev"] == [
        "socket,id=console,fd=$com1,logfile=$trial/linux.log",
        "socket,id=listen,fd=$com3"], "unexpected console wiring")
    check([v for k, v in options if k == "-debugcon"] == ["file:$trial/core.log"],
          "expected theseus log")
    files = ["params", "linux.bin", "initrd", "core.bin"] + (["tail"] if native else [])
    devices = [v for k, v in options if k == "-device"]
    check(devices[0] == "ivshmem-plain,addr=4,memdev=exchange" and
          devices[-1] == "isa-serial,index=2,chardev=listen" and
          len(devices) == len(files)+2, "unexpected guest devices")
    for name, loader in zip(files, devices[1:-1]):
        check(re.fullmatch(re.escape(f"loader,file=$trial/{name},")+r"addr=0x[0-9a-f]+,force-raw=on",
                           loader), "unexpected guest loader")


def run(root, initial, native, *, expected_failure=None):
    from retirecpu.boot import machine
    from .wiring import console

    channels = {"linux": root/"linux.log", "theseus": root/"core.log"}
    with ExitStack() as stack:
        cmd = [os.environ.get("QEMU", "qemu-system-x86_64"), *machine(root)]
        fds = []
        endpoints = console(root, stack, cmd, fds)
        cmd += ["-serial", "null", "-debugcon", f"file:{channels['theseus']}"]
        check(len(fds) == len(set(fds)) == 2, "expected two socket ends")
        args = [arg.replace(str(root), "$trial") for arg in cmd[1:]]
        for fd, label in zip(fds, ("$com1", "$com3")):
            args = [re.sub(rf"fd={fd}(?=,|$)", "fd="+label, arg) for arg in args]
        launch_options(args, native)
        vm = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, pass_fds=fds)
        stack.callback(vm.wait)
        stack.callback(vm.kill)
        for endpoint in endpoints:
            endpoint.close()
        print("standalone qemu pid", vm.pid, flush=True)

        start = time.monotonic_ns()
        timeline = []
        cursors = dict.fromkeys(channels, 0)
        done = None
        halted = False
        while True:
            check(vm.poll() is None, "guest exited before observation ended")
            for owner, path in channels.items():
                if not path.exists():
                    continue
                lines = path.read_text(errors="replace").split("\n")[:-1]
                for line in lines[cursors[owner]:]:
                    if "panic" in line.lower() and "panic=" not in line:
                        raise RuntimeError("\n".join(lines[-15:]))
                    if owner == "theseus" or line.startswith(("retirecpu-", "autonomous-")) or "System halted" in line:
                        us = (time.monotonic_ns() - start) // 1000
                        timeline.append([us, owner, line])
                        print(f"{us/1e6:7.3f}  {owner:7}  {line[:75]}", flush=True)
                        if line.startswith("retirecpu-fail"):
                            check(owner == "theseus" and line == expected_failure, line)
                            done = us
                        if owner == "linux" and line.endswith("reboot: System halted"):
                            halted = True
                        if owner == "theseus" and line.startswith("retirecpu-pass "):
                            check(expected_failure is None, "receiver accepted a bad signal")
                            done = us
                cursors[owner] = len(lines)
            now = (time.monotonic_ns() - start) // 1000
            if done is not None and (expected_failure is None or halted) and now - done >= 150_000:
                break
            if now > 210_000_000:
                raise TimeoutError({k: p.read_text(errors="replace")[-500:] if p.exists()
                                    else "no output" for k, p in channels.items()})
            time.sleep(.015)
    return dict(initial=initial, native=native, nonce=(root/"nonce").read_bytes().hex(),
                args=args, timeline=timeline)


def verify(data):
    """Verify guest output, without inferring register values or memory contents."""
    check(set(data) == {"initial", "native", "nonce", "args", "timeline"}, "capture fields")
    n, native = data["initial"], data["native"]
    check(type(native) is bool and re.fullmatch("[0-9a-f]{32}", data["nonce"]), "trial")
    launch_options(data["args"], native)
    nonce = bytes.fromhex(data["nonce"])
    a, b, c = snapshots(n, nonce)
    events = []
    last = 0
    for us, owner, line in data["timeline"]:
        check(type(us) is int and us >= last and "\n" not in line, "timeline")
        last = us
        check(owner in ("linux", "theseus"), "unexpected channel")
        events.append((owner, line))
    check(len(events) == (17 if native else 14), "event count")
    release = events[1][1]
    check(re.fullmatch(r"retirecpu-release linux [0-9]\S+", release), "linux release")
    expected = [("theseus", "retirecpu-ready theseus 4261412864"),
                ("linux", release), ("linux", "retirecpu-state linux "+a.hex())]
    header = bytearray(512)
    header[8:172] = a + program(n)
    carry, output = [], []
    if native:
        match = re.fullmatch(r"retirecpu-cksum linux pc=602a9f sha256=([a-f0-9]{64})", events[3][1])
        check(match, "native checkpoint")
        expected.append(("linux", match[0]))
        header[172:205] = b"\1" + bytes.fromhex(match[1])
        carry.append(("theseus", "retirecpu-cksum theseus carried="+match[1]))
        result = subprocess.check_output(["cksum"], input=source(nonce), timeout=10).decode().strip()
        output.append(("theseus", "retirecpu-cksum theseus "+result))
    seal = sha256(header[8:480]).hexdigest()
    expected.append(("linux", "autonomous-release "+seal))
    halt = events[len(expected)+1][1]
    check(re.fullmatch(r"\[\s*\d+\.\d+\] reboot: System halted", halt), "linux halt log")
    expected += [("linux", "retirecpu-halt linux"), ("linux", halt),
                 ("theseus", "autonomous-halt "+seal), ("theseus", "retirecpu-adopt theseus")]
    expected += carry + [("theseus", "retirecpu-state theseus "+b.hex()),
                         ("theseus", "autonomous-staged 0"), ("theseus", "autonomous-active 1"),
                         ("theseus", "retirecpu-state theseus "+c.hex())]
    expected += output + [("theseus", "autonomous-finished 1"), ("theseus", f"retirecpu-pass steps={4*n+3} sum={n*(n+1)//2}")]
    check(events == expected, "guest output or order")
    return f"console verified   ccm 777 -> 1554 -> {4*n+3}" + (f"   cksum {result}" if native else "")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial", type=int, default=1000)
    parser.add_argument("--native", action="store_true", help="include the cksum trial")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("-o", "--save", type=Path, help="new JSON capture")
    mode.add_argument("--check", "--replay", type=Path, nargs="+", help="replay saved captures")
    args = parser.parse_args()
    if args.check:
        for path in args.check:
            print(path.name, verify(json.loads(path.read_text())))
        return
    from retirecpu.run import build
    check(not args.save.exists(), "choose a new result path")
    args.save.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        build(root, args.initial, args.native, False, rejoin=True, autonomous=True)
        data = run(root, args.initial, args.native)
    print(verify(data))
    with args.save.open("x") as out:
        json.dump(data, out, indent=2)
        out.write("\n")


if __name__ == "__main__":
    main()
