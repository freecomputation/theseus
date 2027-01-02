#!/usr/bin/env python3
"""Offline audit of application streams, label forwarding and source data."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import audit

HERE = Path(__file__).resolve().parent


def require(ok, *why):
    if not ok:
        raise ValueError(why)


def read(name, record):
    data = gzip.decompress((HERE/name).read_bytes())
    digest = sha256(data).hexdigest()
    require('SHA-256 '+digest in (HERE/record).read_text(), name, digest)
    return data


def chain(rows, src, p, cuts, cold=False):
    """Cuts are numbered by the count of completed requests."""
    state = None
    app = []
    side = src

    def take(who, wanted):
        nonlocal state
        guest, cmd, reply = next(rows).split('\t')
        require(guest==who and (cmd==wanted if wanted else cmd.startswith('2')),
                guest, cmd, wanted)
        state, check = audit.predict(state,cmd)
        require(check==reply, reply, check)
        return cmd,reply

    take(src, '0'+str(p))
    for g in range(1,102):
        cmd, reply = take(side,None)
        require(reply.startswith('R '), g, reply)
        app.append((cmd,reply))
        if g in cuts:
            _, code = take(side,'3')
            require(code.startswith('K ') and state is None,'retirement')
            target = 'L' if side=='T' else 'T'
            _, refusal = take(target if cold else side,'2000000000')
            require(refusal=='INVALID',refusal)
            side = target
            take(side,'1'+str(p)+code[2:].replace(' ',''))
    require(state is None,'no halt')
    take(side,'3')
    return app


def verify_sequences(warm, cold):
    rows = iter(warm.decode('ascii').splitlines())
    reference = {}
    for p in range(6):
        for scenario in range(3):
            runs = [chain(rows,src,p,cuts) for src in 'TL' for cuts in ((),range(1,101))]
            require(all(r==runs[0] for r in runs), p, scenario)
            reference[p,scenario] = runs[0]
    # Remaining warm rows are endpoint, delay and negative controls.
    rows = iter(cold.decode('ascii').splitlines())
    for p,(cut,scenario) in enumerate(((7,0),(69,0),(85,1),(41,2),(100,1),(100,2))):
        for src in 'TL':
            require(chain(rows,src,p,[cut],True)==reference[p,scenario],p,src,cut)
    require(next(rows,None) is None,'unexpected cold records')
    print('All 72 warm and 12 cold application sequences match their uninterrupted controls.')


def main():
    warm = read('trace.tsv.gz','results48.txt')
    cold = read('cold.tsv.gz','cold.txt')
    with TemporaryDirectory() as folder:
        path = Path(folder)/'trace.tsv'
        path.write_bytes(warm)
        audit.audit(path)
        verify_sequences(warm,cold)
        # Tamper after decompression. Check semantic rejection without hashes.
        bad = warm.replace(b'R 00000001',b'R 00000002',1)
        require(bad!=warm,'negative fixture')
        path.write_bytes(bad)
        try:
            audit.audit(path)
        except ValueError:
            pass
        else:
            raise ValueError('accepted corrupted reply')
        try:
            verify_sequences(warm,cold.rsplit(b'\n',2)[0]+b'\n')
        except (StopIteration,ValueError):
            pass
        else:
            raise ValueError('accepted truncated transfer')
    report = subprocess.check_output([sys.executable,'-B',str(HERE/'rank_check.py')])
    require(report==(HERE/'rank.txt').read_bytes(),'rank record')
    print('Rank checks reproduced. Corrupt reply and truncated cold run rejected.')


if __name__ == '__main__':
    main()
