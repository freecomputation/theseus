"""Two jobs exchange one fixed-size file. No seed, history, request ID or expected answer."""
from contextlib import ExitStack
from pathlib import Path
from secrets import randbelow, randbits, SystemRandom
import sys
from run import boot, emit, proposal, rec, check, ZERO

PAIRS = 12


def requests(n):
    return [(randbits(32),randbits(1)) for _ in range(n)]


def send(guests, output, channel):
    work=[]
    for j in range(PAIRS):
        g = 2 + randbelow(99)
        seq = requests(g)
        x,a = seq[0]
        y,b = seq[1]
        other = list(seq)
        other[0] = (x^1,a)
        # Adding 1 does not always commute with XOR 32. Change the addend itself.
        other[1] = (((((y+1)&0xffffffff)^32)-1)&0xffffffff,b)
        work += [(j,seq),(j,other)]
    SystemRandom().shuffle(work)
    with channel.open('xb') as stream:
        for n,(j,seq) in enumerate(work):
            who='TL'[n%2]
            state=ZERO
            log=[]
            for req in seq:
                state=proposal(guests[who],log,state,req)
            stream.write(state)
            emit(output,'send',n,who,j,state.hex(),log)
    check(channel.stat().st_size == 12*PAIRS)
    print('Sent',PAIRS*2,'records of 6 bytes each')


def receive(guests, output, channel):
    data=channel.read_bytes()
    check(len(data)==12*PAIRS,'wrong transfer size')
    for n in range(PAIRS*2):
        who='LT'[n%2]
        state=data[n*6:n*6+6]
        initial=state.hex()
        status=rec.status(state)
        # No client input yet. The suffix is generated here, after reporting status.
        emit(output,'status',n,who,initial,status)
        log=[]
        for req in requests(101-rec.parse(state)[0]):
            state=proposal(guests[who],log,state,req)
        emit(output,'finish',n,who,state.hex(),log)
    print('Recovered',PAIRS*2,'statuses and continued through halt')


def main(mode,base,path,channel):
    with ExitStack() as stack, path.open('x') as out:
        guests={w:stack.enter_context(boot(base,w)) for w in 'TL'}
        {'send':send,'receive':receive}[mode](guests,out,channel)


if __name__=='__main__':
    main(sys.argv[1],*map(Path,sys.argv[2:]))
