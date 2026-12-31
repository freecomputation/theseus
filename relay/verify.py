"""Replay a completed relay against the independent client log.

Only for a trusted local build. No guest code or saved CPU frame is
executed here. The ccm binary is the host CLI built for the trial.
"""
from hashlib import sha256
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zlib

import stock_cases as stock

PAGE = 4096
BLOCK = 32768
IMAGE = 512 << 10
DISK = 8 << 20
TARGETS = (0x602a9f, 0x602ac6, 0x602b13, 0x602b9f, 0x602ba8)
STEPS = (35, 46, 61, 92, 95)
MASK = 0xffffffff


class Mismatch(RuntimeError):
    """The recorded evidence disagrees with the independent replay."""


def check(ok, detail):
    if not ok:
        raise Mismatch(detail)


def digest(data):
    return sha256(data).digest()


def portable_states(budgets=(0, 777, 777, 777, 777, 777, 10000)):
    """Independent evaluation of the fixed seven-instruction ccm workload."""
    program = bytes.fromhex("010003e8 01010001 02020000 04030200 03000100 05000002 07000000")
    ident = bytes.fromhex("00112233445566778899aabbccddeeff")
    prefix = b"TCCM0001" + digest(program) + ident
    states = []
    pc = steps = 0
    halted = False
    reg = [0]*4
    for budget in budgets:
        for _ in range(budget):
            steps += 1
            if pc == 0:
                reg[0] = 1000
            elif pc == 1:
                reg[1] = 1
            elif pc == 2:
                reg[2] += reg[0]
            elif pc == 3:
                reg[3] ^= reg[2]
            elif pc == 4:
                reg[0] -= reg[1]
            elif pc == 5:
                if reg[0]:
                    pc = 2
                    continue
            else:
                halted = True
                break
            pc += 1
        state = prefix + struct.pack(">QII4Q", steps, pc, halted, *reg)
        states.append(state + digest(state))
    check(halted and steps == 4003 and reg[2] == 500500, "portable ccm")
    return states


def reference_states(root):
    """Start over twice, independently of initial/, the journal and the VMs."""
    from trial import IDENTITY, PROGRAM
    check((root/"program").read_bytes() == PROGRAM, "wrong ccm program")
    with tempfile.TemporaryDirectory() as tmp:
        ccm = root.resolve()/"ccm"
        paced, full = Path(tmp)/"paced", Path(tmp)/"full"
        for d in (paced, full):
            d.mkdir()
            (d/"program").write_bytes(PROGRAM)
            subprocess.run([ccm, "init", d, IDENTITY], check=True, timeout=15)
        states = [(paced/"state").read_bytes()]
        for g in range(6):
            status = subprocess.run([ccm, "resume", paced, "777" if g < 5 else "10000"],
                                    timeout=15)
            check(status.returncode == (10 if g < 5 else 0), "paced ccm status")
            states.append((paced/"state").read_bytes())
        subprocess.run([ccm, "run", full, "10000"], check=True, timeout=15)
        check(all(len(s) == 136 for s in states) and states[-1][71] == 1
              and states[-1] == (full/"state").read_bytes(), "continuous ccm")
        check(states == portable_states(), "portable and go ccm disagree")
        return states


def crc_table_entry(i):
    value = i << 24
    for _ in range(8):
        value = ((value << 1) & MASK) ^ (0x04c11db7 if value >> 31 else 0)
    return value


TABLE = tuple(map(crc_table_entry, range(256)))


def crc_prefix(value, data):
    # Raw POSIX cksum accumulator before length bytes and final complement.
    for b in data:
        value = ((value << 8) & MASK) ^ TABLE[(value >> 24) ^ b]
    return value


def inspect_frame(image, g, block, carry):
    words = struct.unpack_from("<31Q", image)
    check(image[:8] == b"THESEUS1" and words[8:13] == (65536, BLOCK*g, 0, g, 0),
          f"frame counters {g}")
    check(words[13] == TARGETS[g-1] and words[30] == STEPS[g-1]
          and not words[14] & ~0x8d5, f"trap {g}")
    # crc_buf saves the caller's byte count, input pointer, accumulator and
    # return pc. Check the pending second read, not just its byte count.
    sp = words[1] - 0x608000
    check(128 << 10 <= sp <= IMAGE-56-BLOCK//2 and sp % 16 == 8, f"stack {g}")
    buf = words[1] + 56
    count, ptr, crc, _, ret = struct.unpack_from("<5Q", image, sp)
    check((count, ptr, crc, ret) == (BLOCK*g-BLOCK//2, buf, carry, 0x602c94),
          f"live accumulator {g}")
    check(image[sp+56:sp+56+BLOCK//2] == block[BLOCK//2:]
          and words[22] == buf + (16 if g == 5 else 0)
          and words[28] == buf + BLOCK//2, f"pending data {g}")
    # Independently reconstruct the live scalar operands of this pinned
    # implementation's first 16-byte loop iteration. Each table contribution
    # is the CRC of the contributing byte in an otherwise zero block.
    b = block[BLOCK//2:BLOCK//2+16]
    d = int.from_bytes(b[:4], "big")
    if g == 1:  # Just before xor edx,eax.
        eax, edx = carry, d
    elif g == 2:  # Only the first table lookup has reached edx.
        eax, edx = carry ^ d, crc_prefix(0, b[4:5] + bytes(11))
    elif g == 3:  # Seven table contributions have been combined.
        partial = bytearray(16)
        partial[0] = b[0] ^ (carry >> 24)
        for j in (4, 7, 8, 11, 12, 15):
            partial[j] = b[j]
        eax, edx = carry ^ d, crc_prefix(0, partial)
    else:
        edx = crc_prefix(carry, b)
        eax = ((carry ^ d) >> 8) & 255 if g == 4 else edx
    check((words[15], words[18]) == (eax, edx), f"live cpu operands {g}")
    if g == 5:
        check(not words[14] & 0x40, "branch state")


def inspect(raw, seed, states, first, challenges, digests, port=None):
    check(first in (0, 1) and len(seed) == 6*BLOCK and len(raw) == DISK, "bad inputs")
    for values, n, width in ((challenges, 7, 32), (digests, 6, 64)):
        check(len(values) == n and all(isinstance(v, str) and
              re.fullmatch("[0-9a-f]{%d}" % width, v) for v in values)
              and len(set(values)) == n, "bad witness transcript")

    # Sequence numbers originate in the handshake. Anchor to the first
    # receipt and require exact 32-bit progression thereafter.
    client, snd, rcv = struct.unpack_from(">HII", raw, PAGE+64+8)
    check(client != 0 and (port is None or client == port), "client port")
    want = bytearray(DISK)
    meta = bytearray(PAGE)
    meta[:8] = b"STOCKCK1"
    meta[8:40] = digest(bytes(IMAGE))
    meta[352:384] = stock.PINS["cksum"]
    source = bytearray(seed)
    for i in range(6):
        chunk = seed[i*BLOCK:(i+1)*BLOCK]
        off = ((i+1) << 20) + (800 << 10)
        want[off:off+BLOCK] = chunk
        struct.pack_into(">I", meta, 128+4*i, BLOCK)
        meta[160+32*i:192+32*i] = digest(chunk)
        source[i*BLOCK:i*BLOCK+16] = bytes.fromhex(challenges[i])
    output = subprocess.check_output(["cksum"], input=source, timeout=15)

    parent = receipt = bytes(32)
    carry = 0
    for g in range(7):
        base = (g+1) << 20
        if g:
            block = source[(g-1)*BLOCK:g*BLOCK]
            carry = crc_prefix(carry, block[:BLOCK//2])
            meta[384+16*(g-1):384+16*g] = block[:16]
            frame = b""
            if g < 6:
                start = base + (16 << 10)
                frame = raw[start:start+IMAGE]
                inspect_frame(frame, g, block, carry)
                # Opaque frame bytes are pinned by the peer's digest below.
                want[start:start+IMAGE] = frame
            carry = crc_prefix(carry, block[BLOCK//2:])
            out = output if g == 6 else b""
            start = base + (600 << 10)
            want[start:start+len(out)] = out
            meta[8:40], meta[40:72] = digest(frame), digest(out)
            struct.pack_into(">QQQ", meta, 72, len(out), g*BLOCK, len(out))
        header = (b"TCSM0001" + struct.pack(">QQ", g, g) + parent + digest(meta)
                  + states[g] + bytes([first])).ljust(PAGE, b"\0")
        want[base:base+3*PAGE] = 2*header + meta
        parent = digest(header)
        if not g:
            continue
        check(parent.hex() == digests[g-1], f"witness digest {g}")
        if g > 1:
            system = ("linux", "netbsd")[(first+g-1) % 2]
            snd = (snd + len(f"{g} {system} {parent.hex()}\n")) & MASK
            rcv = (rcv + len(f"ack {g} {challenges[g]}\n")) & MASK
        wire = (b"WIRETCP1" + struct.pack(">HIIB", client, snd, rcv, g)
                + challenges[g].encode("ascii"))
        wire += struct.pack(">I", zlib.crc32(wire))
        page = (receipt + parent + wire).ljust(PAGE, b"\0")
        want[g*PAGE:(g+1)*PAGE] = page
        receipt = digest(page)

    selector = ("# GRUB Environment Block\nowner=done\ngeneration=6\n"
                f"head={parent.hex()}\nreceipt={receipt.hex()}\n")
    want[512:1536] = selector.encode("ascii").ljust(1024, b"#")
    check(want == raw, "disk mismatch")
    return output.decode("ascii").strip(), client, receipt.hex()


def verify(root, first, challenges, digests, port=None):
    result, client, tip = inspect((root/"disk").read_bytes(), (root/"seed").read_bytes(),
                                  reference_states(root), first, challenges, digests, port)
    print("verified cksum", result, "ccm 136/136, disk 8388608/8388608")
    print("verified five live crc prefixes, trap pcs", *(hex(pc) for pc in TARGETS))
    print("verified six tcp receipts, client port", client, "receipt tip", tip)
