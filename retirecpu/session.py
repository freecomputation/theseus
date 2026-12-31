"""Match the PTY recording to the receiver, observer and TCP witness."""
import json
from pathlib import Path
import re

from bridge.run import check
from capstone.film import screens
from .display import row, conclusions
from .verify import verify, controls


def inspect(path, data):
    verify(data)
    check(data["native"] and data["tcp"] and not data["reject"], "recorded mode")
    check(len(list(screens(path))) > 10, "terminal output")
    terminal = "".join(json.loads(line)[2] for line in path.read_text().splitlines()[1:])
    run, end = terminal.replace("\r\n","\n").split("\x1b[H\x1b[2J\x1b[3J")
    check("cat demo/quote.txt\n"+Path("demo/quote.txt").read_text() in end, "quotation")
    command = "python3 -um retirecpu.run --native --tcp -o build/cpu.json"
    body = run.split(command+"\n")[1].splitlines()
    check(body[0] == "building linux initramfs and theseus receiver", "startup")
    for i, role in enumerate(("client", "server"), 1):
        check(re.fullmatch(role+r" qemu pid [0-9]+", body[i]), "missing guest process")
    parked = data["samples"]["parked"][1][0]
    observations = iter(["linux and theseus both executing",
                         f"cpu 0  hlt=1  if=0  rip={parked['RIP']:#x}",
                         "cpu 0  hlt=1  if=0  rip unchanged"])
    expected = []
    for event in data["timeline"]:
        if event[2].startswith(("retirecpu-release ", "retirecpu-adopt ")):
            expected.append("qmp      "+next(observations))
        expected.append(row(*event))
    expected.append("qmp      "+next(observations))
    expected.extend(conclusions(data))
    expected.append(f"verify   {controls(data)} altered captures rejected")
    actual = [re.sub(r"^\s*\d+\.\d{3}  (?=qmp )","",line) for line in body[3:]]
    check(actual == expected+["freecomputation / theseus $ clear"], "terminal results")
    print("verified terminal output, halt, stream, checksum and quotation")


if __name__ == "__main__":
    root = Path("retirecpu/results")
    inspect(root/"theseus-cpu-retirement.cast", json.loads((root/"recorded.json").read_text()))
