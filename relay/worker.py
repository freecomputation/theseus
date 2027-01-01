"""One witness process. One chance to acquire a specific predecessor epoch."""
import json
import sys
from witness import Log


def emit(value):
    print(json.dumps(value),flush=True)


def run(path):
    log=Log(path)
    emit(log.g)
    expected=json.loads(input())
    def pause(point):
        if len(sys.argv)>2 and sys.argv[2]==point:
            emit(['paused',point])
            input()

    epoch=log.claim(expected,pause)
    if epoch is None:
        emit(None)
        return
    latest=log.db.execute('select reply from events order by id desc limit 1').fetchone()
    emit([epoch,log.g,latest[0] if latest else None])
    for request in sys.stdin:
        n,x,cmd,line,stop=json.loads(request)

        def gate(point):
            if point==stop:
                # Test barrier only. No commit acknowledgement goes to the client.
                emit(['paused',point])
                input()

        emit(log.accept(epoch,n,x,cmd,line,gate if stop else None))


if __name__=='__main__':
    run(sys.argv[1])
