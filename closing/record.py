"""A single application record. Readers and writers cooperate on a local Linux directory."""
import fcntl
import os
from pathlib import Path
import signal
import sys

END = 779 << 32  # 779 * 2**32 nonterminal Full ranks
LIMIT = END + (8 << 32)
POINTS = ('staged', 'renamed', 'synced')


def check(test, *message):
    if not test:
        raise ValueError(message)


def size(g):
    return min(g+1, 8) << 32


START = [0, 0]
for generation in range(1, 102):
    START.append(START[-1] + size(generation))
check(START[101] == END and START[102] == LIMIT, 'offset')


def pack(rank, device):
    return (2*(rank+1) + device).to_bytes(6, 'big')


def parse(data):
    check(len(data) == 6, 'wrong length')
    if data == bytes(6):
        return 0, -1, 0, 0, 0
    n, d = divmod(int.from_bytes(data, 'big'), 2)
    rank = n-1
    check(0 <= rank < LIMIT, 'bad rank', rank)
    g = next(i for i in range(1, 102) if rank < START[i+1])
    extra, s = divmod(rank-START[g], 1 << 32)
    check(g != 1 or d == s & 1, 'impossible first bit')
    return g, rank, (g+extra) % 8, s, d


def status(data):
    """Produce status without any input or disclosed request number."""
    g, _, c, s, d = parse(data)
    if g == 0:
        return 'READY 0'
    total = history = 0
    for j in range(min(10*g, 1000)):
        total += 1000-j
        history ^= total
    machine = (4003, 6, 1, 0) if g == 101 else (40*g, 4, 0, 1001-10*g)
    fields = (g, *machine, 1, total, history, s, c)
    return 'R' + ''.join(f' {v:08x}' for v in fields) + f' {d}'


def load(folder):
    data = (folder/'head').read_bytes()
    parse(data)
    return data


def install(folder, data):
    """Provision a private fresh store from its entire logical payload."""
    parse(data)
    folder.mkdir()
    with (folder/'head').open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(folder, old, new, point='normal'):
    """Compare and replace. Producers are trusted for the application transition."""
    def cut(stage):
        if stage == point:
            os.kill(os.getpid(), signal.SIGKILL)

    check(point in POINTS + ('normal',), 'unknown failure point')
    check(parse(new)[0] == parse(old)[0]+1, 'gap')
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if load(folder) != old:
            return 'stale'
        with (folder/'stage').open('wb') as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        cut('staged')
        os.replace(folder/'stage', folder/'head')
        cut('renamed')
        os.fsync(fd)
        cut('synced')
        return 'committed'
    finally:
        os.close(fd)


if __name__ == '__main__':
    # A fresh process with no reference trace or previous input log.
    folder = Path(sys.argv[1])
    if len(sys.argv) == 2:
        print(status(load(folder)))
    else:
        old, new = [bytes.fromhex(x) for x in sys.argv[2:4]]
        point = sys.argv[4]
        if point == 'race':
            print('ready', flush=True)
            check(input() == 'go', 'barrier')
            point = 'normal'
        print(publish(folder, old, new, point))
