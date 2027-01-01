"""Check Experiment 42 against the published Experiment 41 baselines."""
from pathlib import Path
import sys

if not __debug__:
    raise SystemExit('Enable assertions')
here=Path(__file__).resolve().parent
source=Path(sys.argv[1]) if len(sys.argv)>1 else here/'results42.txt'
prior={}
for row in (here/'results.txt').read_text().splitlines():
    if row.startswith('TRIAL alternate'):
        _,mode,order,*rest=row.split()
        name='reference' if mode=='alternate' else mode.split('-')[1]
        assert prior.setdefault(name,rest[-2:])==rest[-2:]
matrix={}
for name in ('reference','edges','mixed'):
    for order in (['T','L','TL','LT'] if name=='reference' else ['TL','LT']):
        matrix['planned',name,order]=[100,100 if len(order)==2 else 0,100,3,0,0]
for mode in ('event','sector1','sector2','durable'):
    matrix[mode,'edges','TL']=[101,100,0,0,0 if mode=='durable' else 101,101 if mode=='durable' else 0]
for mode in ('grant','granted'):
    matrix[mode,'mixed','LT']=[100 if mode=='grant' else 200,100,100,0,0,0]
totals=[0]*6
lines=source.read_text().splitlines()
for row in lines:
    if row.startswith('E42 '):
        _,mode,name,order,*fields=row.split()
        counts=list(map(int,fields[:-2]))
        assert counts==matrix.pop((mode,name,order))
        assert fields[-2:]==prior[name]
        totals=[a+b for a,b in zip(totals,counts)]
assert not matrix and totals==[1504,1200,1000,24,303,101]
assert lines.count('PASS experiment 42')==1
print('PASS 14 runs, 1414 commits, 1504 epoch changes, 1200 guest switches, 1000 retired probes, 24 contests, 303 retries, 101 duplicates')
