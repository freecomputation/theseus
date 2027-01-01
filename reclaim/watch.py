"""Observe the retired page table, then read the former Linux range after parking."""
from autonomous.watch import Observer as Passive
from bridge.run import check
from . import memory

MESSAGES = {
    "reclaim-start 65280":"cpu 1 clearing 255 MiB of former linux ram",
    "reclaim-clean 65280":"65,280 pages checked   dispatching ccm",
}


def progress(t, line):
    return f"{t/1e6:7.3f}  theseus  {MESSAGES[line]}"


class Observer(Passive):
    def __init__(self, root):
        super().__init__(root)
        self.ram = {"events":[]}

    def event(self, t, owner, line):
        if line.startswith("reclaim-"):
            check(owner == "theseus" and line in MESSAGES, "unexpected reclamation event")
            self.ram["events"].append([t,owner,line])
            print(progress(t,line), flush=True)
        else:
            super().event(t,owner,line)

    def poll(self, samples, qmp, registers, read, us):
        super().poll(samples, qmp, registers, read, us)
        if "staged" in samples and "before" not in self.ram:
            self.ram["before"] = memory.sample_before(samples,read)
            check(registers(qmp)[1] == samples["parked"][1][1], "late page table read")
            self.ram["read_us"] = us()
            print(f"{self.ram['read_us']/1e6:7.3f}  qmp      linux page table at {self.ram['before']['root']:#x}",
                  flush=True)

    def finish(self, samples, qmp, read, peer, start):
        check(all(r["HLT"] for r in samples["finished"][1]), "read requires parked cpus")
        self.ram["after"] = memory.sample_after(read)
        return super().finish(samples,qmp,read,peer,start)
