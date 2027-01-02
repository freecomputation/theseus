"""Adversarial checks of the exact scope of the record and commit discipline."""
from pathlib import Path
from tempfile import TemporaryDirectory

from record import parse, pack, check, publish, status, load, install, LIMIT, START
import run
import verify


def must_reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(('unexpected acceptance',args))


def check_record():
    need=1 + (1556+16)*(1<<32)
    check((need-1).bit_length()==43 and 2*LIMIT+1 < 1<<43)
    count=0
    for g in range(1,102):
        for rank in (START[g],START[g+1]-1):
            for bit in (0,1):
                data=pack(rank,bit)
                if g==1 and (rank&1)!=bit:
                    must_reject(parse,data)
                    continue
                gen,k,c,s,d=parse(data)
                check((gen,k,d)==(g,rank,bit))
                check(status(data)==verify.status((0,g,c,s,d)))
                count+=1
    for data in (b'',bytes(5),bytes(7),bytes(5)+b'\x01',pack(LIMIT,0),
                 (1<<43).to_bytes(6,'big'),b'\xff'*6):
        must_reject(parse,data)
    check(count==402)
    print('Initial, active and halted classes',need,'fixed bits', (need-1).bit_length())
    print(count,'valid boundary statuses, 9 invalid records rejected')


def control():
    # Concrete histories specified by x=0,0 and x=1,32 with b=0.
    a,_=verify.advance(verify.ZERO,0,0)
    b,_=verify.advance(a,0,0)
    c,_=verify.advance(verify.ZERO,1,0)
    d,_=verify.advance(c,32,0)
    initial,first,second,alternative=[bytes.fromhex(verify.label(q)) for q in (verify.ZERO,a,b,d)]
    check(status(second)[:-1]==status(alternative)[:-1] and second!=alternative)
    with TemporaryDirectory() as tmp:
        box=Path(tmp)/'store'
        install(box,initial)
        must_reject(publish,box,initial,second)
        check(publish(box,initial,first)=='committed')
        check(publish(box,first,second)=='committed')
        check(publish(box,initial,first)=='stale' and load(box)==second)
        # These invalid uses are deliberate negative controls in a private temporary directory.
        # An identifier alone cannot detect a client that changes the payload on retry.
        check(run.request(None,[],box,2,(1,1))==('cached',status(second)))
        # A writer bypassing the compare step can overwrite newer state.
        (box/'head').write_bytes(first)
        check(parse(load(box))[0]==1)
        # Two uncoordinated stores can both accept the same operation.
        fork=Path(tmp)/'fork'
        install(fork,first)
        check([publish(store,first,second) for store in (box,fork)]==['committed']*2)
        # A one-bit error at an in-range code point is invisible to the decoder.
        changed=second[:-1]+bytes([second[-1]^1])
        check(changed==alternative and status(changed)!=status(second))
    print('Confirmed rollback on bypass, two local accepts on fork, undetected in-range change')
    print('Conflicting retry payload returns the cached response. Immutable requests required.')


if __name__=='__main__':
    check_record()
    control()
