"""Record an actual interactive Bash PTY as an asciicast v2 file.

Only the literal commands below are sent to the terminal. Never read
or execute commands from a recording. These commands launch disposable
guests using the prerequisites described in the repository.
"""
import argparse
import codecs
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import signal
import struct
import tempfile
import termios
import time

WIDTH, HEIGHT = 88, 22
PROMPT = "freecomputation / theseus $ "


def record(path, status, test=False, retirecpu=False, rejoin=False, autonomous=False, reclaim=False):
    commands = ['"$QEMU" --version | head -1', "time python3 -u -m demo.bridge",
                "clear", "time python3 -u -m demo.swap",
                "clear", "cat demo/quote.txt"]
    if retirecpu:
        commands = [commands[0], "python3 -um retirecpu.run --native --tcp -o build/cpu.json",
                    "clear", "cat demo/quote.txt"]
    if rejoin:
        commands = [commands[0], "python3 -um rejoin.run -o build/rejoin.json",
                    "clear", "cat demo/quote.txt"]
    if autonomous:
        commands = [commands[0], "python3 -um autonomous.standalone --native -o build/s.json",
                    "clear", "python3 -um autonomous.run --retry -o build/auto.json",
                    "clear", "cat demo/quote.txt"]
    if reclaim:
        commands = [commands[0], "python3 -um reclaim.run --retry -o build/ram.json",
                    "clear", "python3 -m reclaim.inspect build/ram.json",
                    "clear", "cat demo/quote.txt"]
    if test:
        commands = ["tty", "stty size", "clear", "cat demo/quote.txt"]
    with path.open("x",encoding="utf-8") as output:
        begin = time.monotonic()
        header = {"version":2,"width":WIDTH,"height":HEIGHT,
                  "timestamp":int(time.time()),"title":"theseus | live QEMU experiments",
                  "env":{"TERM":"xterm","SHELL":"/bin/bash"}}
        print(json.dumps(header), file=output,flush=True)
        pid,fd = pty.fork()
        if not pid:
            fcntl.ioctl(0,termios.TIOCSWINSZ,struct.pack("HHHH",HEIGHT,WIDTH,0,0))
            env = dict(os.environ, TERM="xterm", COLUMNS=str(WIDTH), LINES=str(HEIGHT),
                       PS1=PROMPT, TIMEFORMAT="elapsed %3R s   user %3U s   system %3S s",
                       QEMU=os.environ.get("QEMU","qemu-system-x86_64"), HISTFILE="/dev/null", LC_ALL="C.UTF-8", NO_COLOR="1",
                       THESEUS_STATUS=str(status),
                       PROMPT_COMMAND='printf "%s\\n" "$?" > "$THESEUS_STATUS"')
            os.execve("/bin/bash",["bash","--noprofile","--norc","--noediting","-i"],env)
        buf = ""
        decoder = codecs.getincrementaldecoder("utf-8")()

        def poll(timeout):
            nonlocal buf
            if not select.select([fd],[],[],max(0,timeout))[0]:
                return
            try:
                data = os.read(fd,16384)
            except OSError as e:
                if e.errno == errno.EIO:
                    raise RuntimeError("terminal closed") from e
                raise
            if not data:
                raise RuntimeError("no terminal output")
            text = decoder.decode(data)
            if text:
                t = round(time.monotonic()-begin,6)
                print(json.dumps([t,"o",text],ensure_ascii=False),file=output,flush=True)
                print(text,end="",flush=True)
                buf = (buf+text)[-4096:]

        def prompt():
            nonlocal buf
            timeout = time.monotonic()+600
            while not buf.endswith(PROMPT):
                if time.monotonic()>=timeout:
                    raise TimeoutError("shell command")
                poll(.25)
            if status.read_text().strip() != "0":
                raise RuntimeError("failed command")
            buf = ""

        def pause(seconds):
            until = time.monotonic()+(.10 if test else seconds)
            while time.monotonic()<until:
                poll(until-time.monotonic())

        try:
            prompt()
            pause(1.1)
            hold = 10 if (rejoin or autonomous or reclaim) else 9 if retirecpu else 5
            for cmd in commands:
                os.write(fd,cmd.encode())
                pause(.35 if cmd=="clear" else 1.1)
                os.write(fd,b"\r")
                prompt()
                pause(.65 if cmd=="clear" else 1 if cmd.startswith('"') else 6 if cmd.startswith("cat ") else hold)
            os.write(fd,b"\x04")
            _,code = os.waitpid(pid,0)
            if code:
                raise RuntimeError("shell failure")
        except BaseException:
            try:
                os.kill(pid,signal.SIGHUP)
            except ProcessLookupError:
                pass
            raise
        finally:
            os.close(fd)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("dest",type=Path,help="new .cast file")
    p.add_argument("--test",action="store_true",help="test just the terminal, without QEMU")
    p.add_argument("--retirecpu",action="store_true",help="record the two-vcpu linux handoff")
    p.add_argument("--rejoin",action="store_true",help="record CPU reuse with the live client")
    p.add_argument("--autonomous",action="store_true",help="record standalone and retry trials")
    p.add_argument("--reclaim",action="store_true",help="record RAM reuse and verify the map")
    args=p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        record(args.dest,Path(folder)/"status",args.test,args.retirecpu,args.rejoin,args.autonomous,args.reclaim)
