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
    expected = ["-machine","pc","-cpu","max","-accel","tcg","-m","320",
                "-smp","2,sockets=1,cores=2,threads=1","-display","none","-no-reboot",
                "-nic","none","-monitor","none","-kernel","$trial/boot.elf",
                "-object","memory-backend-memfd,id=exchange,size=1M,share=on",
                "-device","ivshmem-plain,addr=4,memdev=exchange"]
    loaders = [("params",0x200000),("linux.bin",0x1000000),
               ("initrd",0xa000000),("core.bin",0x12000000)]
    if native:
        loaders.append(("tail",0x121f0000))
    for name,addr in loaders:
        expected.extend(["-device",f"loader,file=$trial/{name},addr={addr:#x},force-raw=on"])
    expected.extend(["-chardev","socket,id=console,fd=$com1,logfile=$trial/linux.log",
                     "-serial","chardev:console","-chardev","socket,id=listen,fd=$com3",
                     "-device","isa-serial,index=2,chardev=listen","-serial","null",
                     "-debugcon","file:$trial/core.log"])
    check(args == expected, "unexpected standalone launch options")


def display(us,owner,line):
    from retirecpu.display import row
    if line.startswith(("reclaim-", "fence-")):
        return f"{us/1e6:7.3f}  {owner:7}  {line}"
    if not line.startswith("autonomous-"):
        return row(us,owner,line,linux=1)
    kind, value = line.split()
    label = {"autonomous-release":"published seal "+value[:16],
             "autonomous-halt":"halt received   seal "+value[:16],
             "autonomous-staged":"cpu 0 checked state   restarting cpu 1",
             "autonomous-active":f"cpu {value} running theseus",
             "autonomous-finished":f"cpu {value} finished"}[kind]
    return f"{us/1e6:7.3f}  {owner:7}  {label}"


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
        print("server   qmp=off   monitor=none   nic=none   stdin=/dev/null",flush=True)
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
                        print(display(us,owner,line), flush=True)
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


def verify(data, *, startup=None):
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
    if startup is not None:
        check(not native and startup in ("normal", "missing", "late"), "startup profile")
    finisher = 0 if startup in ("missing", "late") else 1
    extra = [("theseus", "fence-denied 1")] if startup == "late" else []
    check(len(events) == (17 if native else 14) + len(extra), "event count")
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
                         ("theseus", "autonomous-staged 0"), *extra,
                         ("theseus", f"autonomous-active {finisher}"),
                         ("theseus", "retirecpu-state theseus "+c.hex())]
    expected += output + [("theseus", f"autonomous-finished {finisher}"), ("theseus", f"retirecpu-pass steps={4*n+3} sum={n*(n+1)//2}")]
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
