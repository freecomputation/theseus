"""Additional checks specific to the seven published two-vCPU captures."""
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path

from bridge.run import check
from .boot import CORE
from .verify import controls, verify


@dataclass(frozen=True)
class Trial:
    nonce: str
    initial: int
    patch: int
    native: bool = False
    tcp: bool = False
    reject: bool = False


TRIALS = {
    "ccm.json": Trial("558cebdff4b17598d9d87a28a95bf502", 1000, 107),
    "native-117.json": Trial("8886935566103d67b94bb55175e8f342", 1001, 117, native=True),
    "tcp-107.json": Trial("6243af54394aa4cd3e578e4cc5564825", 4096, 107, tcp=True),
    "recorded.json": Trial("795fc57a61dce9e38a2fba3fbb672331", 1000, 107, native=True, tcp=True),
    "run-107.json": Trial("04dc66fbbf3df6420a0393d6fdde4c9b", 1337, 107, native=True, tcp=True),
    "run-117.json": Trial("d1235b6a2ccbd022a83f25e49bb811c6", 2049, 117, native=True, tcp=True),
    "run-corrupt.json": Trial("4c077222529d1197b89ff84a3c81bcd2", 1000, 107, reject=True),
}

# Protected-mode payload, starting after the bzImage setup sectors.
LINUX = {
    107: "d9d12d7963448e532961fb27a0dd0242d240202521c265d3e7890143571a1ecd",
    117: "4202e29909fa8e51b471845a3ce3e95bb6aa5411f11d8489c37a568d8e38a707",
}
BOOT = "478d999e4950258ecf5f84b41d80fe65092e4d9fdab908119577826960e8ee9d"
# Receiver digest and offset of the instruction following the success HLT.
CCM = ("a25e5ed50a5bfe7b9b3eb086eadd693b473213e325894a3f9ad72ee6b7709f34", 0xBC2)
NATIVE = ("b67662dc950695a8fb041e30385a2686a3fe5d7ebd2061eb286fc257d32504c1", 0x12E2)
# Instruction starts from objdump -d core.elf for both pinned receivers.
# Do not accept an address in the middle of a multi-byte instruction.
POLL = {0x4F0, 0x4F2, 0x4F4, 0x4F9, 0x4FB, 0x4FE, 0x503}
WAIT = {0x530, 0x532, 0x534, 0x539, 0x53B, 0x53D, 0x53F, 0x544, 0x546}


def inspect(trial, data):
    check(data["nonce"] == trial.nonce and data["initial"] == trial.initial and
          data["native"] is trial.native and data["tcp"] is trial.tcp and
          data["reject"] is trial.reject, "unexpected archived trial")
    release = f"retirecpu-release linux 6.12.{trial.patch}+deb13-cloud-amd64"
    check(data["timeline"][1][2] == release, "unexpected archived release")
    digest, success = NATIVE if trial.native else CCM
    images = data["images"]
    check(images["boot.elf"] == BOOT and images["linux.bin"] == LINUX[trial.patch]
          and images["core.bin"] == digest, "unexpected archived image")
    samples = data["samples"]
    halted = next(t for t, _, line in data["timeline"] if line.endswith("reboot: System halted"))
    check(halted <= samples["parked"][0], "halt message after parked sample")
    for stage, offsets in (("running", POLL), ("parked", WAIT),
                           ("finished", {0x122 if trial.reject else success})):
        eip = samples[stage][1][1]["EIP"]
        check(type(eip) is int and eip - CORE in offsets, f"unexpected cpu 1 eip at {stage}")


def check_archive(root):
    check({p.name for p in root.glob("*.json")} == set(TRIALS), "wrong capture set")
    total = 0
    for name, trial in TRIALS.items():
        data = json.loads((root/name).read_text())
        summary = verify(data)
        inspect(trial, data)
        count = controls(data)
        total += count
        print(name, summary, f"({count} controls)")

        # This valid instruction address is still inside core.bin, but it
        # follows the timer loop. The generic CPU range test cannot catch it.
        late = deepcopy(data)
        late["samples"]["parked"][1][1]["EIP"] = CORE + 0x548
        try:
            inspect(trial, late)
        except ValueError as err:
            if str(err) != "unexpected cpu 1 eip at parked":
                raise
        else:
            raise ValueError(f"{name}: accepted receiver past the wait")
    print(f"{len(TRIALS)} archived trials, {total} replay controls, "
          f"{len(TRIALS)} post-wait eip controls")


if __name__ == "__main__":
    check_archive(Path(__file__).with_name("results"))
