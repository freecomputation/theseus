"""Passive handoff measurements. The VM owns both ends of the console link."""
from bridge.run import check
from retirecpu.boot import CORE
from rejoin.watch import mapping, startup


class Observer:
    quiet = {"retirecpu-tcp ready", "retirecpu-halt linux", "retirecpu-adopt theseus"}

    def __init__(self, root):
        self.events, self.maps = [], []
        self.vector = startup(root)
        self.middle = None

    def event(self, t, owner, line):
        self.events.append([t, owner, line])
        if line.startswith("autonomous-halt "):
            print(f"{t/1e6:7.3f}  theseus  halt line received   seal {line.split()[-1][:16]}",flush=True)

    def poll(self, samples, qmp, registers, read, us):
        if not self.events:
            return
        line = self.events[-1][2]
        if line == "autonomous-staged 0" and "staged" not in samples:
            cpus = registers(qmp)
            check("parked" in samples and cpus[1]==samples["parked"][1][1],
                  "missed the parked Linux processor")
            check(read(0x9000,len(self.vector))==self.vector,"startup vector")
            self.middle = read(CORE+0xf1008,136)
            samples["staged"] = [us(),cpus]
            print(f"{us()/1e6:7.3f}  qmp      cpu 1 still halted   step 1554 saved by cpu 0",flush=True)
        if line == "autonomous-active 1" and "active" not in samples:
            cpus = registers(qmp)
            check(cpus[0]["HLT"]==1 and cpus[1]["HLT"]==0 and
                  CORE<=cpus[1]["EIP"]<CORE+65536, "missed CPU 1 execution")
            samples["active"] = [us(),cpus]
            print(f"{us()/1e6:7.3f}  qmp      cpu 0 parked   cpu 1 executing theseus",flush=True)

    def finish(self, samples, qmp, read, peer, start):
        check(self.middle and self.middle == read(CORE+0xf1008,136), "missing middle snapshot")
        self.maps.append(mapping(qmp))
        check(self.maps[0]==self.maps[1] and not qmp.events,"CPU identity or machine event")
        return dict(events=self.events,maps=self.maps,middle=self.middle.hex(),
                    final=read(CORE+0xf2000,136).hex(),vector=self.vector.hex(),
                    wire_us=(peer.begin_ns-start)//1000 if peer else None)
