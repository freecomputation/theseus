"""Negative controls over private in-memory copies of a completed run."""
import struct
import zlib

from .verify import inspect, reference_states, Mismatch, PAGE, digest


def verify_faults(root, first, challenges, digests, port=None):
    raw = (root/"disk").read_bytes()
    seed = (root/"seed").read_bytes()
    states = reference_states(root)
    inspect(raw, seed, states, first, challenges, digests, port)
    reject_changes(raw, seed, states, first, challenges, digests, port)


def reject_changes(raw, seed, states, first, challenges, digests, port):
    """Use an already validated journal, online or in a clean checkout."""
    rejected = []

    def reject(label, disk=raw, nonces=challenges, reports=digests):
        try:
            inspect(disk, seed, states, first, nonces, reports, port)
        except Mismatch:
            rejected.append(label)
            return
        raise RuntimeError(f"verifier accepted {label}")

    frame = (6 << 20) + (16 << 10)
    stack = struct.unpack_from("<Q", raw, frame+8)[0] - 0x608000
    for label, off in (
        ("selector", 512+26),
        ("seed", (1 << 20)+(800 << 10)),
        ("mirror", (3 << 20)+PAGE+88),
        ("input challenge", (4 << 20)+2*PAGE+384),
        ("pc", frame+104),
        ("steps", frame+240),
        ("register", frame+144),
        ("zero flag", frame+112),
        ("accumulator", frame+stack+16),
        ("pending input", frame+stack+56),
        ("frame digest", frame+1024),
        ("receipt crc", 2*PAGE+64+51),
        ("receipt chain", 5*PAGE),
        ("output", (7 << 20)+(600 << 10)),
        ("padding", len(raw)-1),
    ):
        copy = bytearray(raw)
        copy[off] ^= 0x40 if label == "zero flag" else 1
        reject(label, copy)

    # Recompute the final CRC and selector so a verifier that only checks
    # internal hashes would accept a shifted sequence or wrong peer.
    for label, offset in (("port", 8), ("snd", 10), ("rcv", 14), ("ack", 19)):
        copy = bytearray(raw)
        pos = 6*PAGE+64
        if offset == 19:
            copy[pos+offset] = ord("0") if copy[pos+offset] != ord("0") else ord("1")
        else:
            copy[pos+offset] ^= 1
        struct.pack_into(">I", copy, pos+51, zlib.crc32(copy[pos:pos+51]))
        tip = digest(copy[6*PAGE:7*PAGE])
        start = copy.index(b"receipt=", 512, 1536)+8
        copy[start:start+64] = tip.hex().encode("ascii")
        reject(label, copy)

    reject("witness replay", nonces=[challenges[1]] + list(challenges[1:]))
    reject("report ordering", reports=list(reversed(digests)))
    reject("missing report", reports=digests[:-1])
    print("verified", len(rejected), "offline rejections", ", ".join(rejected))
