#!/usr/bin/env python3
"""Export, stop the source QEMU process, then create a fresh destination."""
from hashlib import sha256
from pathlib import Path
import sys
from contextlib import contextmanager

import audit
from live import VM, GUESTS, NAMES, OTHER, Trial, expected, require, sequences


@contextmanager
def boot(base, side, out):
    guest = VM(base,side)
    try:
        yield Trial({side: guest},out)
    finally:
        # VM.stop kills and waits before we construct the next VM.
        guest.stop()
        require(guest.p.poll() is not None, 'source still running')


def run(base, path):
    seed, wrap, targeted = [seq for _,seq in sequences()]
    cases = [(7,seed), (69,seed), (85,wrap), (41,targeted), (100,wrap), (100,targeted)]
    with path.open('x',encoding='ascii',newline='\n') as out:
        for p,(cut,seq) in enumerate(cases):
            ref = list(expected(seq,p))
            for src in GUESTS:
                dst = OTHER[src]
                with boot(base,src,out) as first:
                    first.start(src,p)
                    for i in range(cut):
                        first.step(src,*seq[i],ref[i][0])
                    wire = first.export(src,ref[cut-1][1])
                # The host keeps the oracle and test inputs for verification.
                # Only the fixed profile and returned rank are installed.
                with boot(base,dst,out) as last:
                    last.ask(dst,'2000000000','INVALID')
                    last.load(dst,p,wire)
                    for i in range(cut,101):
                        last.step(dst,*seq[i],ref[i][0])
                    last.ask(dst,'3','INVALID')
                print('cold',NAMES[p],src,'to',dst,'cut',cut,'label',wire,'remaining',101-cut)
    # No inherited guest state in the transcript: every new owner starts
    # with either a reset or a refusal that it must produce while empty.
    rows = path.read_text(encoding='ascii').splitlines()
    require(len(rows)==12*106,len(rows))
    for i in range(0,len(rows),106):
        state = None
        direction = rows[i][0]
        transfers = 0
        previous = None
        for row in rows[i:i+106]:
            side,cmd,reply = row.split('\t')
            if side != direction:
                require(state is None and cmd=='2000000000',row)
                direction = side
                transfers += 1
            if cmd[0]=='1':
                require(previous == (int(cmd[1]),int(cmd[2:],16)),row)
            if reply.startswith('K '):
                previous = state[0],int(reply[2:].replace(' ',''),16)
            state,correct = audit.predict(state,cmd)
            require(reply==correct,row,correct)
        require(transfers==1 and state is None and previous is not None,i)
    print('12 cold transfers, 24 guest boots,',len(rows),'exchanges checked')
    print('Cold SHA-256',sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
