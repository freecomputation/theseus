"""Boot the shipped CD via SeaBIOS and exercise both console paths."""
from contextlib import ExitStack
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from host.run import Observer


def check(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def trial(iso, cpu, memory, keyboard=None):
    with ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        control, guest = socket.socketpair()
        stack.enter_context(control)
        stack.enter_context(guest)
        args = [os.environ.get("QEMU", "qemu-system-x86_64"),
                "-machine", "pc", "-accel", "tcg", "-cpu", cpu, "-m", str(memory),
                "-boot", "d", "-cdrom", str(iso), "-display", "none", "-nic", "none",
                "-monitor", "none", "-serial", keyboard or "stdio",
                "-chardev", f"socket,id=ctl,fd={guest.fileno()}", "-mon", "chardev=ctl,mode=control"]
        vm = subprocess.Popen(args, pass_fds=[guest.fileno()], stdin=subprocess.PIPE,
                              stdout=stack.enter_context((tmp/"log").open("wb")))
        stack.callback(vm.wait)
        stack.callback(vm.kill)
        guest.close()
        monitor = Observer(control, stack)

        def screen():
            path = tmp/"screen"
            monitor.query("pmemsave", val=0xb8000, size=4000, filename=str(path))
            raw = path.read_bytes()[::2].decode("ascii", "replace")
            return "\n".join(raw[i:i+80].rstrip() for i in range(0,2000,80)).rstrip()

        def wait(suffix):
            deadline = time.monotonic()+15
            while time.monotonic()<deadline:
                check(vm.poll() is None, "unexpected VM exit")
                log = screen() if keyboard else (tmp/"log").read_bytes().decode().replace("\r","")
                if log.rstrip().endswith(suffix):
                    return log
                time.sleep(.03)
            raise TimeoutError((suffix, log[-500:]))

        def command(line, result):
            vm.stdin.write(line.encode()+b"\r\n")
            vm.stdin.flush()
            wait(result+"\ntheseus>")

        wait("Type help for commands.\ntheseus>")
        final = "step 4003  pc 6  sum 500500  complete"
        if keyboard:
            for key in ["r", "u", "n", "ret"]:
                monitor.query("send-key", keys=[dict(type="qcode",data=key)], **{"hold-time":30})
                time.sleep(.1)
            wait("theseus> run\n"+final+"\ntheseus>")
        else:
            first = "step 777  pc 5  sum 175279  ready"
            command("restore", "no saved state")
            command("help", "halt     stop the CPU")
            command("x"*80, "line too long")
            command("bad", "unknown command")
            command("STEP", first)
            command("save", "saved "+first)
            command("run", final)
            command("reset", "step 0  pc 0  sum 0  ready")
            command("restore", "restored "+first)
            command("rux\x7fn", final)
            command("status", final)
            check(final in screen(), "VGA scroll or serial mirror failed")
            check("RESET" not in monitor.events, monitor.events)
            vm.stdin.write(b"reboot\n")
            vm.stdin.flush()
            log = wait("Type help for commands.\ntheseus>")
            monitor.query("query-status")  # drain asynchronous reset events
            check(log.count("Theseus  i386")==2 and "RESET" in monitor.events, log)
            command("restore", "no saved state")
            vm.stdin.write(b"halt\n")
            vm.stdin.flush()
            wait("halted")
            regs = monitor.query("human-monitor-command", **{"command-line":"info registers"})
            check("HLT=1" in regs, regs)
        print(cpu, memory, "MiB", "keyboard/VGA" if keyboard else "serial/VGA", "passed")


if __name__ == "__main__":
    image = Path(sys.argv[1] if len(sys.argv)>1 else "build/theseus.iso").resolve(strict=True)
    trial(image, "qemu32", 32)
    trial(image, "max", 128)
    trial(image, "core2duo", 64, keyboard="none")
    trial(image, "qemu64", 64, keyboard="null")
