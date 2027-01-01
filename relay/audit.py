"""Validate the trial matrix and independently recompute every output digest."""
from pathlib import Path
from oracle import predicted
import csv
import sys

if not __debug__:
    raise SystemExit('Run without -O')
here=Path(__file__).resolve().parent
lines=(Path(sys.argv[1]) if len(sys.argv)>1 else here/'results.txt').read_text().splitlines()
reference=list(csv.DictReader((here.parent/'exchange/results.csv').open()))
assert len(reference)==101


expected={'alternate':predicted([(int(r['input'],16),int(r['cmd'])) for r in reference]),
          'alternate-edges':predicted([((0,0xffffffff,1,0x80000000)[i%4],1) for i in range(101)]),
          'alternate-mixed':predicted([((i*0x9e3779b9+0x73afc518)&0xffffffff,(i//3)%2) for i in range(101)])}
cases={(mode,order,0) for mode in expected for order in ('TL','LT')}
cases.update(('false',order,n) for order in ('TL','LT') for n in (1,2,49,100,101))
cases.update(('mid','TL',n) for n in range(1,102))
cases.update((mode,'TL',n) for mode in ('before','after') for n in (1,2,49,50,99,100,101))
for row in lines:
    if row.startswith('TRIAL '):
        _,mode,order,cut,k,changes,n,commits,count,h,d=row.split()
        assert (cut,changes,commits,count)==('cut','changes','commits','101')
        cases.remove((mode,order,int(k)))
        assert int(n)==(100 if mode in expected else 0)
        assert (h,d)==expected.get(mode,expected['alternate'])
assert not cases, sorted(cases)[:3]
for item in ['E38 totals [14490, 14490, 14490, 14430]',
             'WIRE T 49 corrected 1176 rejected','WIRE L 49 corrected 1176 rejected',
             'PASS experiments 37-41']:
    assert lines.count(item)==1,item
assert sum(row.startswith('E37 masks=1226') and 'witness=17' in row for row in lines)==1
print('PASS 131 trials, 13231 committed reports, 600 alternating transfers, 115 guest losses')
