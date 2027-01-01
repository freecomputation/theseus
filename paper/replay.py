"""Reconstruct the Experiment 35 collision and check the published evidence.

Run python3 paper/replay.py in Theseus. Python 3.10+, standard library only.
The optional --trace prints the predicted wrong history as CSV. The observed
wrong run is recorded by its first difference, counts and disk digest.
The live observer compares all its reports with the Experiment 33 control.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack

ROOT = Path(__file__).resolve().parents[1]
MASK = 2**32 - 1


def rol(x, k):
    k %= 32
    return ((x << k) | (x >> (32 - k))) & MASK


def requests():
    x, plan = 0x9a3145b7, 0x73afc518
    for _ in range(101):
        x ^= (x << 13) & MASK
        x ^= x >> 17
        x ^= (x << 5) & MASK
        plan = (1664525 * plan + 1013904223) & MASK
        yield x, plan >> 31


def prefix_zero(stream, phase):
    """Short frame for (1,1,stream) or (2,2,stream)."""
    body, check = 0, 48 * phase
    for i in range(1, 48):
        if i & (i - 1):
            if stream & 1:
                check ^= i
                body |= 1 << (i - 1)
            stream >>= 1
    for i in (1, 2, 4, 8, 16, 32):
        if check & i:
            body |= 1 << (i - 1)
    return body | (((body.bit_count() + phase) % 2) << 47)


def check_collision():
    stream, cmd = next(requests())
    assert cmd == 0
    odd, even = (prefix_zero(stream, p) for p in (1, 0))
    received = odd ^ (1 << 15) ^ (1 << 31)
    assert received == even ^ (1 << 47)
    # With physical bit 49 restored, the same received odd word is two
    # flips from either report, so a distance-one decoder rejects.
    assert ((received | (1 << 48)) ^ even).bit_count() == 2
    assert (received ^ odd).bit_count() == 2
    return received.to_bytes(6, 'little').hex(' ')


def run(collision):
    disk = bytearray([0xa5]) * (1 << 20)
    g = stream = cursor = sectors = 0
    reports = []
    # At generation g the first 10*g additions have completed, up to
    # the halt. Use arithmetic series sums and their cumulative XOR.
    sums = [n * (2001 - n) // 2 for n in range(1001)]
    xor = [0]
    for value in sums[1:]:
        xor.append(xor[-1] ^ value)
    for x, cmd in requests():
        stream = rol(stream, 5) ^ ((x + g) & MASK)
        g += 1
        n, halted = min(10 * g, 1000), int(g == 101)
        steps, pc = (4003, 6) if halted else (40 * g, 4)
        r0 = 1001 - n - halted
        start = cursor
        for _ in range(cmd + 1):
            seed = (g * 0x01010101 ^ sums[n] ^ stream ^ x ^ cursor * 0x9e3779b9) & MASK
            off = (8 + cursor) * 512
            disk[off:off+512] = pack('<128I', *(rol(seed, j) ^ j for j in range(128)))
            cursor = (cursor + 1) % 8
            sectors += 1
        reports.append(f'{g},{x:08x},{cmd},{steps},{pc},{halted},{r0},1,'
                       f'{sums[n]},{xor[n]},{stream:08x},{start},{cursor}')
        if g == 1:
            first_disk = sha256(disk).hexdigest()
            if collision:
                assert cursor == 1
                g, cursor = 2, 2  # False correction. No request or disk operation.
        if halted:
            break
    assert halted
    return reports, sectors, first_disk, sha256(disk).hexdigest()


def verify():
    received = check_collision()
    archive = (ROOT / 'split-results.txt').read_text().splitlines()
    header, *reference = (ROOT / 'exchange/results.csv').read_text().splitlines()

    def record(prefix):
        row, = [line.removeprefix(prefix) for line in archive if line.startswith(prefix)]
        return dict(part.split('=', 1) for part in row.split())

    good, sectors, first, digest = run(False)
    baseline = record('PASS a ')
    assert good == reference and len(good) == 101
    assert sectors == int(baseline['sectors']) and digest == baseline['disk']
    wrong, sectors, initial, other = run(True)
    assert first == initial and other != digest
    assert len(wrong) == 100 and wrong[0] == good[0]
    assert all(a != b for a, b in zip(good[1:], wrong[1:]))
    assert wrong[-1].split(',')[8] == good[-1].split(',')[8] == '500500'
    for tag, name in [('PHASE', 'EXTENDED shift '), ('SPLIT', 'SPLIT collision ')]:
        ctrl = record(tag + '-CONTROL ')
        result = record(name)
        assert int(ctrl['requests']) == len(wrong)
        assert ctrl['first_changed_report'] == wrong[1]
        assert int(result['accepted']) == len(wrong) - 1
        assert int(result['sectors']) == sectors and result['disk'] == other
    for name in ('guarddouble', 'guardmixed', 'guardpad'):
        result = record('SPLIT ' + name + ' ')
        assert result['exit'] == '35' and result['disk'] == first
        assert result['accepted'] == '0' and result['inspected'] == '1'
    return received, header, good, wrong, digest, other


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', action='store_true', help='print the modeled collision CSV')
    args = parser.parse_args()
    wire, header, good, wrong, baseline, collision = verify()
    if args.trace:
        print(header, *wrong, sep='\n')
    else:
        print('Identical received bytes:', wire)
        print('Request 2, reference:   ', good[1])
        print('Request 2, collision:   ', wrong[1])
        print('Reference disk after 101 requests:', baseline)
        print('Collision disk after 100 requests:', collision)
        print('Both sums are 500500. All three guard refusals match the first disk.')
