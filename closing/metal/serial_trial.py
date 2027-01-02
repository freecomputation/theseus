#!/usr/bin/env python3
"""Opt-in serial application trial. No device discovery or kernel boot."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import gzip
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import termios
import time
import tty

FUTURE = Path(__file__).resolve().parents[2] / 'future'
sys.path.insert(0, str(FUTURE))
import audit
import live


def port(name):
    path = Path(name).resolve(strict=True)
    if not re.fullmatch(r'/dev/tty(USB|ACM)[0-9]+', str(path)) or not path.is_char_device():
        raise ValueError('use a dedicated USB serial adapter on Linux')
    return path


@contextmanager
def serial(path):
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            config = termios.tcgetattr(fd)
            config[2] = (config[2] | termios.CLOCAL | termios.CREAD) & ~(termios.CRTSCTS | termios.CSTOPB)
            config[4] = config[5] = termios.B115200
            termios.tcsetattr(fd, termios.TCSANOW, config)
            os.set_blocking(fd, True)
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, old)
    finally:
        os.close(fd)


class Peer:
    def __init__(self, fd):
        self.fd = fd

    def line(self, timeout=8):
        deadline = time.monotonic() + timeout
        data = bytearray()
        while len(data) <= 160:
            if not select.select([self.fd], [], [], max(0, deadline-time.monotonic()))[0]:
                raise TimeoutError('no complete serial reply')
            chunk = os.read(self.fd, 162)
            if not chunk:
                raise EOFError('disconnected')
            data.extend(chunk)
            if b'\n' in data:
                if data.index(10) != len(data)-1:
                    raise ValueError('unexpected extra serial bytes')
                return data[:-1].decode('ascii')
        raise ValueError('overlong serial reply')

    def ask(self, cmd):
        if os.write(self.fd, cmd.encode('ascii')) != len(cmd):
            raise OSError('short command write')
        return self.line()


def run(t, l, trace, *, two_c=False):
    # No command until both peers have independently announced themselves.
    for side, peer in [('T', t), ('L', l)]:
        banner = peer.line(180)
        expect = r'LINUX [!-~]+' if side == 'L' or two_c else 'THESEUS'
        if not re.fullmatch(expect, banner):
            raise ValueError(side, 'unexpected banner', repr(banner))
        print(side, banner, flush=True)
    with trace.open('x', encoding='ascii', newline='\n') as out:
        suite = live.Trial({'T': t, 'L': l}, out)
        suite.chains()
        suite.boundaries()
        suite.delay()
        suite.matches()
        suite.collisions()
    audit.audit(trace)
    if trace.read_bytes() != gzip.decompress((FUTURE/'trace.tsv.gz').read_bytes()):
        raise ValueError('trace differs from paired QEMU run')
    print('Application transcript equals paired QEMU record. Target type requires independent evidence.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_subparsers(dest='mode', required=True)
    server = mode.add_parser('serve')
    server.add_argument('adapter', type=port)
    server.add_argument('program', type=Path)
    trial = mode.add_parser('run')
    trial.add_argument('rust', type=port)
    trial.add_argument('linux', type=port)
    trial.add_argument('trace', type=Path)
    args = parser.parse_args()
    if args.mode == 'serve':
        with serial(args.adapter) as fd:
            subprocess.run([args.program.resolve(strict=True)], stdin=fd, stdout=fd, check=True)
    else:
        if args.rust.samefile(args.linux) or args.trace.exists():
            parser.error('choose two distinct adapters and a new trace')
        with serial(args.rust) as t, serial(args.linux) as l:
            print(datetime.now(timezone.utc).isoformat(), 'ready, start targets now', flush=True)
            run(Peer(t), Peer(l), args.trace)
            print(datetime.now(timezone.utc).isoformat(), 'done')


if __name__ == '__main__':
    main()
