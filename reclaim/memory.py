"""Read-only, fixed-layout RAM checks for the diskless two-CPU pc."""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import struct

from bridge.run import check, program
from bridge.verify import snapshots
from retirecpu.boot import CORE

PAGE = 4096
CHUNK = 8 << 20
ACTIVE = 4 << 20
TASK = 16 << 20
PAGES = 160
PTE = CORE + 0x34000 + 8*8
# The two live allocations and these three spans partition the 255 MiB
# high RAM entry from retirecpu.boot.prepare. All endpoints are exclusive.
SPANS = ((1 << 20, ACTIVE), (ACTIVE + PAGES*PAGE, TASK),
         (TASK + 5*PAGE, 256 << 20))
TASK_SHA = "22afb72185c52ba67dcd972f83be061bc08ac95ecafa1a3be1b05c3835125d80"


def root_address(samples):
    linux = samples["parked"][1][1]
    root = linux["CR3"] & -PAGE
    check(linux["HLT"] == 1 and linux["CR0"] & (1 << 31) and
          any(lo <= root and root+PAGE <= hi for lo, hi in SPANS),
          "Linux paging root outside the zeroed spans")
    return root


def root_page(root, page):
    entries = [[i, f"{word:016x}"] for i, word in enumerate(struct.unpack("<512Q", page))
               if word]
    check(any(int(word, 16) & 1 for _, word in entries), "empty Linux paging root")
    return dict(root=root, entries=entries, sha256=sha256(page).hexdigest())


def sample_before(samples, read):
    root = root_address(samples)
    return root_page(root, read(root, PAGE))


def scan(read):
    rows = []
    for lo, hi in SPANS:
        digest = sha256()
        for address in range(lo, hi, CHUNK):
            length = min(hi-address, CHUNK)
            block = read(address, length)
            check(len(block) == length, "short physical read")
            digest.update(block)
        rows.append([lo, hi-lo, digest.hexdigest()])
    return rows


@lru_cache(maxsize=1)
def zero_spans():
    # Independently recalculate the expected digest for every exact length.
    zeros = memoryview(bytes(CHUNK))
    return scan(lambda address, length: zeros[:length])


def mapping(raw):
    check(len(raw) == PAGES*8, "native page table length")
    for i, (pte,) in enumerate(struct.iter_unpack("<Q", raw)):
        expected = (1 << 63) | (ACTIVE + PAGE*i) | 7
        check(pte & ~0x60 == expected, "native frame or permissions")
        # The resumed utility imports the saved 512 KiB through this mapping.
        if i < 128:
            check(pte & 0x60 == 0x60, "missing accessed or dirty bit")
    return dict(entries=raw.hex(), sha256=sha256(raw).hexdigest())


def sample_after(read):
    """Both CPUs must be parked while scanning, as checked by the runner."""
    zero = scan(read)
    check(zero == zero_spans(), "unexpected residue in reclaimed RAM")
    task = read(TASK, 5*PAGE)
    check(len(task) == 5*PAGE, "short task read")
    arena = read(ACTIVE, PAGES*PAGE)
    check(len(arena) == PAGES*PAGE, "short arena read")
    return dict(zero=zero, task=TASK, code=task[:135].hex(),
                task_sha256=sha256(task).hexdigest(), arena=ACTIVE,
                counters=list(struct.unpack_from("<3Q", arena, 72)),
                ptes=mapping(read(PTE, PAGES*8)))


def verify(data):
    """Bind the independently sampled RAM to the two completed workloads."""
    before = data["reclaim"]["before"]
    page = bytearray(PAGE)
    for i, word in before["entries"]:
        check(type(i) is int and 0 <= i < 512 and isinstance(word, str) and
              len(word) == 16 and all(c in "0123456789abcdef" for c in word),
              "bad paging root entry")
        struct.pack_into("<Q", page, i*8, int(word, 16))
    check(before == root_page(root_address(data["samples"]), page), "Linux paging root")

    after = data["reclaim"]["after"]
    code = bytes.fromhex(after["code"])
    check(len(code) == 135 and sha256(code).hexdigest() == TASK_SHA, "ccm interpreter")
    task = bytearray(5*PAGE)
    task[:len(code)] = code
    n = data["initial"]
    _, _, final = snapshots(n, bytes.fromhex(data["nonce"]))
    regs = struct.unpack_from(">4Q", final, 72)
    struct.pack_into("<5I", task, PAGE, *regs, 1)
    task[PAGE+64:PAGE+92] = program(n)
    ptes = mapping(bytes.fromhex(after["ptes"]["entries"]))
    counters = [65536, len(data["resume"]["stdout"]), 1]
    check(data["resume"]["active"] == counters, "native execution counts")
    check(after == dict(zero=zero_spans(), task=TASK, code=code.hex(),
                        task_sha256=sha256(task).hexdigest(), arena=ACTIVE,
                        counters=counters, ptes=ptes), "reclaimed RAM mismatch")


def controls(data):
    count = 0

    def alter(path, value):
        nonlocal count
        bad = deepcopy(data)
        target = bad
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        try:
            verify(bad)
        except ValueError:
            count += 1
            return
        raise AssertionError(f"accepted alteration to {path}")

    first = ("reclaim", "before")
    last = ("reclaim", "after")
    alter(first+("entries",), [])
    alter(first+("sha256",), "00"*32)
    alter(first+("root",), TASK)
    alter(("samples", "parked", 1, 1, "CR3"), ACTIVE)
    for i in range(len(SPANS)):
        for j in range(3):
            alter(last+("zero", i, j), 0 if j < 2 else "00"*32)
    alter(last+("zero",), data["reclaim"]["after"]["zero"][:-1])
    alter(last+("task",), CORE+0x20000)
    alter(last+("code",), "00"*135)
    alter(last+("task_sha256",), "00"*32)
    alter(last+("arena",), CORE+0x100000)
    alter(last+("counters", 0), 32768)
    alter(last+("ptes", "sha256"), "00"*32)
    for idx, mask in ((0, 0x40), (127, 0x20), (128, PAGE), (159, 1 << 63)):
        raw = bytearray.fromhex(data["reclaim"]["after"]["ptes"]["entries"])
        old, = struct.unpack_from("<Q", raw, idx*8)
        struct.pack_into("<Q", raw, idx*8, old ^ mask)
        alter(last+("ptes",), dict(entries=raw.hex(), sha256=sha256(raw).hexdigest()))
    return count
