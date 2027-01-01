"""Validate the live or published experiment without running a VM."""
from pathlib import Path
from hashlib import sha256
import csv
import json
import sys
from oracle import predicted

if not __debug__:
    raise SystemExit("Enable assertions")
here=Path(__file__).resolve().parent
files=[Path(s) for s in sys.argv[1:]] or [here/'results43.txt']
lines=[s for f in files for s in f.read_text().splitlines()]
with (here.parent/'exchange/results.csv').open() as f:
    ref=[(int(r['input'],16),int(r['cmd'])) for r in csv.DictReader(f)]
assert len(ref)==101
seqs={'reference':ref,
      'edges':[((0,4294967295,1,2147483648)[i%4],1) for i in range(101)],
      'mixed':[((i*2654435769+0x73afc518)%2**32,i//3%2) for i in range(101)]}
digests={k:predicted(v) for k,v in seqs.items()}
expected=set()
for name,cut in zip(seqs,(1,50,100)):
    for order in ('TL','LT'):
        tag=name+order
        expected.add(('E43','planned',name,order,'100','0','100','100',*digests[name]))
        expected.add(('ARRIVE',tag,str(cut),str(101-cut),*digests[name]))
        prefix=seqs[name][:cut]
        reports,images=[],[]
        predicted(prefix,lambda r,d:(reports.append(r),images.append(d)))
        count=min(8,sum(1+cmd for x,cmd in prefix))
        sectors=[[i,images[-1][512*i:512*i+512].hex()] for i in range(count)]
        body=json.dumps([1,tag,1,{'events':reports,'output':sectors}],
                        separators=(',',':'),sort_keys=True).encode()
        expected.add(('DEPART',tag,str(cut),str(len(body)),sha256(body).hexdigest()))
for point in 'sealing sealed partial staged published activating active retired'.split():
    expected.add(('E43',point,'edges','TL','100','100','100','100',*digests['edges']))
for order in ('TL','LT'):
    seeds=[s.split()[2] for s in lines if s.startswith('SEED '+order+' ')]
    assert len(seeds)==1 and len(seeds[0])==8
    seed=int(seeds[0],16)
    traces=set()
    for j in range(34):
        x=seed^(0 if j==0 else 2**((j-1)%32))
        seq=[(x,0),(32 if j==33 else 0,0)]+seqs['mixed'][2:]
        rows=[]
        h,d=predicted(seq,lambda r,_:rows.append(r))
        traces.add(h)
        if j==0:
            first=rows
            disk=d
        elif j==33:
            assert rows[1:]==first[1:] and d==disk
        else:
            for k,(a,b) in enumerate(zip(first,rows)):
                assert int(a.split()[9],16)^int(b.split()[9],16)==2**((j-1+5*k)%32)
        expected.add(('VARY',order,str(j),'%08x'%x,rows[-1].split()[9],h,d))
    assert len(traces)==34
assert sum(s.startswith('SEED ') for s in lines)==2
for line in lines:
    if line.startswith(('E43 ','DEPART ','ARRIVE ','VARY ')):
        expected.remove(tuple(line.split()))
assert not expected,sorted(expected)[:2]
for mark in ('CONTROLS 8 rejected','PASS local replacement','DISTINCT runner boot verified',
             'PASS departure: source databases removed, workers and guests stopped',
             'PASS arrival: 74 cross-runner continuations',
             'PASS variation TL 32 persistent differences and one cancellation',
             'PASS variation LT 32 persistent differences and one cancellation'):
    assert lines.count(mark)==1,mark
print('PASS 14 local runs, 1400 journal moves, 800 mover deaths, 74 cross-runner runs, 8888 reports')
