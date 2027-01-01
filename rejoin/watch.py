"""Gates for one parked AP on the isolated two-processor TCG PC."""
import socket
import subprocess
from bridge.run import check
from bridge.verify import snapshots
from retirecpu.boot import CORE


def mapping(qmp):
    rows = qmp.query("query-cpus-fast")
    result = sorted([[x["cpu-index"], x["qom-path"], x["thread-id"]] for x in rows])
    check([r[0] for r in result] == [0,1], "expected two cpus")
    return result


def startup(root):
    elf = root/"boot.elf"
    symbols = subprocess.check_output(["nm","-n",elf], text=True)
    offsets = {line.split()[2]:int(line.split()[0],16)-0x100000
               for line in symbols.splitlines() if len(line.split()) == 3}
    obj = root/"boot.raw"
    subprocess.run(["objcopy","-O","binary",elf,obj], check=True)
    v = obj.read_bytes()[offsets["second"]:offsets["second_end"]]
    check(0 < len(v) <= 4096,"startup page length")
    return v


class Monitor:
    quiet = {"retirecpu-tcp ready", "retirecpu-halt linux", "retirecpu-adopt theseus"}

    def __init__(self, root, initial, stack, fds, cmd, deny=None):
        check(deny in (None,"A","B","C"), "unknown gate")
        self.deny = deny
        self.events, self.grants, self.maps = [], [], []
        self.vector = startup(root)
        self.middle = self.final = b""
        self.states = list(snapshots(initial, (root/"nonce").read_bytes()))
        a, b = socket.socketpair()
        self.gate = stack.enter_context(a)
        stack.enter_context(b)
        fds.append(b.fileno())
        cmd.extend(["-chardev",f"socket,id=grant,fd={b.fileno()}",
                    "-device","isa-serial,index=2,chardev=grant"])

    def event(self, t, line):
        self.events.append([t,line])

    def poll(self, samples, qmp, registers, read, us):
        i = len(self.grants)
        if len(self.events) <= i or i == 3 or "handoff" not in samples:
            return
        event = self.events[i][1]
        check(event == ("rejoin-wait 0","rejoin-staged 0","rejoin-active 1")[i],
              "gate order")
        now = registers(qmp)
        bsp, ap = now
        if i < 2:
            check(ap == samples["parked"][1][1] and ap["HLT"]==1 and not ap["RFL"]&512 and
                  bsp["HLT"]==0, "linux halt changed before release")
            check(read(0x9000,len(self.vector))==self.vector, "reserved startup code changed")
        if i == 0:
            check(bytes.fromhex(samples["handoff"][1])[8:144] == self.states[0], "input snapshot")
            print(f"{us()/1e6:7.3f}  gate     linux halted on cpu 1   release cpu 0",flush=True)
        if i == 1:
            self.middle = read(CORE+0xf1008,136)
            check(self.middle == self.states[1], "step 1554 in receiver memory")
            samples["staged"] = [us(),now]
            print(f"{us()/1e6:7.3f}  gate     step 1554 verified   permit cpu 1 init + sipi",flush=True)
        if i == 2:
            check(bsp["HLT"] == 1 and ap["HLT"] == 0 and CORE<=ap["EIP"]<CORE+65536 and
                  ap["CR3"]==0 and ap["CPL"]==0, "former linux cpu did not return")
            samples["active"] = [us(),now]
            print(f"{us()/1e6:7.3f}  gate     cpu 0 parked   cpu 1 in theseus   release cpu 1",flush=True)
        check(not qmp.events, "unexpected machine event")
        key = "ABC"[i]
        if self.deny == key:
            print(f"test     send invalid byte at gate {key}",flush=True)
            key = "!"
        self.grants.append([us(),key])
        self.gate.sendall(key.encode("ascii"))

    def finish(self, samples, qmp, read, peer, start):
        end = samples["finished"][1]
        if self.deny:
            self.maps.append(mapping(qmp))
            check(all(cpu["HLT"]==1 for cpu in end), "failed to park")
            return dict(events=self.events, grants=self.grants, maps=self.maps,
                        middle=read(CORE+0xf1008,136).hex(), final=read(CORE+0xf2000,136).hex(),
                        vector=self.vector.hex(), deny=self.deny)
        check(end[0]==samples["active"][1][0] and end[1]["HLT"]==1, "final cpu state")
        self.final = read(CORE+0xf2000,136)
        check(self.final == self.states[2] and self.middle==read(CORE+0xf1008,136),
              "checkpoint memory mismatch")
        self.maps.append(mapping(qmp))
        check(self.maps[0]==self.maps[1] and not qmp.events,"cpu identity or machine change")
        return dict(events=self.events, grants=self.grants, maps=self.maps,
                    middle=self.middle.hex(), final=self.final.hex(), vector=self.vector.hex(),
                    wire_us=(peer.begin_ns-start)//1000 if peer else None)
