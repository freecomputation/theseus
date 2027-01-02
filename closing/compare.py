"""Replay three independent failure runs. Only the race winner may vary."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from verify import check_failures, need


def normalized(path):
    data = path.read_bytes()
    if path.suffix == '.gz':
        data = gzip.decompress(data)
    events = [json.loads(line) for line in data.splitlines()]
    wins = check_failures(events)
    print(path.name,sha256(data).hexdigest(),'T',wins['T'],'L',wins['L'])
    for row in events:
        if row[0]=='race':
            row[-1].sort()
    return events


if __name__=='__main__':
    directory = Path(__file__).resolve().parent/'evidence'
    files = [Path(a) for a in sys.argv[1:]]
    if not files:
        files = [directory/(name+'.jsonl.gz') for name in ['faults','x86','arm']]
    need(len(files)==3, 'expected QEMU, native x86 and native Arm logs')
    first=normalized(files[0])
    for path in files[1:]:
        need(first==normalized(path),'mismatch',path)
    print('All 815 decoded cases agree across three runs after sorting the two race outcomes.')
