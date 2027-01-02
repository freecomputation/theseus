#!/usr/bin/env python3
"""Software-only UART substitute. No physical device or QEMU access."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from serial_trial import FUTURE, Peer, port, run, serial


@contextmanager
def process(program):
    master, slave = os.openpty()
    try:
        with serial(os.ttyname(slave)) as fd:
            p = subprocess.Popen([program], stdin=fd, stdout=fd)
            try:
                yield Peer(master)
            finally:
                p.kill()
                p.wait(timeout=5)
    finally:
        os.close(master)
        os.close(slave)


def check_guards(trace):
    class WrongPeer:
        def line(self, timeout):
            return "UNEXPECTED"

        def ask(self, cmd):
            raise AssertionError('command sent without valid banners')

    try:
        run(WrongPeer(), WrongPeer(), trace)
    except ValueError as e:
        if 'unexpected banner' not in e.args or trace.exists():
            raise
    else:
        raise AssertionError('accepted unexpected banner')
    try:
        port(__file__)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted regular file as serial port')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rust', action='store_true', help='run Rust and C instead of two C processes')
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        c, rust, trace = [Path(work)/x for x in ('linux', 'rust', 'trial.tsv')]
        check_guards(trace)
        subprocess.run(['gcc', '-O2', '-Wall', '-Wextra', '-Werror', FUTURE/'init.c', '-o', c], check=True)
        if args.rust:
            subprocess.run(['rustc', '--edition=2021', '-C', 'overflow-checks=yes', '-O',
                            Path(__file__).with_name('native.rs'), '-o', rust], check=True)
        print('Software-only, pseudo-terminals,', 'Rust and C' if args.rust else 'C and C', flush=True)
        with process(rust if args.rust else c) as t, process(c) as l:
            run(t, l, trace, two_c=not args.rust)


if __name__ == '__main__':
    main()
