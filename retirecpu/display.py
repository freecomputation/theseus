"""Short, live terminal views of the full captured records."""
import struct

from .peer import verify_stream


def row(t, owner, line, *, linux=0):
    prefix = f"{t/1e6:7.3f}  {owner:7}  "
    words = line.split()
    kind = words[0].removeprefix("retirecpu-")
    if kind == "ready":
        text = f"cpu {1-linux} waiting   mailbox {int(words[-1]):#x}"
    elif kind == "release":
        text = f"cpu {linux} running   "+words[-1]
    elif kind == "wire":
        block = bytes.fromhex(words[2])
        port, snd, rcv, report = struct.unpack_from(">HIIB", block, 8)
        text = f"tcp {port}  report {report}  snd.nxt {snd}  rcv.nxt {rcv}"
    elif kind == "state":
        steps, pc = struct.unpack_from(">QI", bytes.fromhex(words[2]), 56)
        text = f"ccm  step {steps}  pc {pc}"
    elif kind == "cksum":
        if words[2].startswith("pc="):
            text = f"cksum  pc 0x{words[2][3:]}  frame {words[3][7:23]}"
        elif words[2].startswith("carried="):
            text = "cksum  received frame "+words[2][8:24]
        else:
            text = f"cksum  {words[2]}  {words[3]} bytes"
    elif kind == "adopt":
        text = f"cpu {1-linux} reading checkpoint"
    elif kind == "halt":
        text = f"cpu {linux} requesting halt"
    elif kind == "pass":
        text = " ".join(words[1:])
    elif "System halted" in line:
        text = line.split("] ",1)[1]
    else:
        text = line.removeprefix("retirecpu-")
    return prefix+text


def conclusions(data):
    if data["tcp"]:
        states = [bytes.fromhex(line.split()[-1]) for _,_,line in data["timeline"]
                  if line.startswith("retirecpu-state ")]
        _, _, port, gaps = verify_stream(data["peer"], (states[0], states[-1]))
        wire = data["peer"]["client"][-2].removeprefix("witness-wire ")
        yield f"peer     tcp {port}  {wire}  report gap {gaps[0]/1e6:.3f} s"
    if data["native"]:
        yield "verify   cksum "+data["resume"]["stdout"].strip()+" matches independent run"
    yield "verify   damaged header rejected" if data["reject"] else "verify   handoff passed"
