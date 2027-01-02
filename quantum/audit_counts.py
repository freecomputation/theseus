#!/usr/bin/env python3
"""Score a saved run from raw records, without Qiskit. Counts are paired by input."""
import csv
import json
from pathlib import Path
from random import Random
from statistics import mean,stdev
import sys

from independent import bit_prediction, effects, exported_probability
from theseus_qubit import chain_qasm


def read(base):
    meta = json.loads((base/'run.json').read_text())
    if meta.get('status')!='complete' or meta.get('kind') not in ('SIMULATION','IBM QPU'):
        raise ValueError('Incomplete or unrecognized run')
    if meta['kind']=='IBM QPU' and not meta.get('job_id'):
        raise ValueError('No provider job identifier')
    if (meta['pairs'],meta['shots_per_circuit'])!=(1024,16):
        raise ValueError('Unexpected budget')
    def rows(name):
        with (base/name).open() as f:
            return list(csv.DictReader(f))
    plan = rows('schedule.csv')
    data = rows('counts.csv')
    if len(plan)!=len(data) or len(plan)!=2048:
        raise ValueError('Missing data')
    pairs = {}
    results = {}
    classical = []
    ideal = []
    no_flip_controls = 0
    group = {word:op for op,word in effects(3).items()}
    # Check the complete schedule including the scramble masks, independently.
    generator=Random(47001)
    expected=[]
    for k in range(1024):
        bits=f'{generator.randrange(8):03b}'
        query=str(generator.randrange(3))
        a,b=(generator.choice(sorted(group)) for _ in range(2))
        for arm,mask in [('intact','000'),('scrambled',f'{generator.randrange(8):03b}')]:
            expected.append((k,arm,bits,query,a,b,mask))
    generator.shuffle(expected)
    if len(group)!=48:
        raise ValueError('Wrong group size')
    for i,(p,c) in enumerate(zip(plan,data)):
        if p['row']!=c['row'] or p['row']!=str(i):
            raise ValueError('Row mismatch')
        pair=int(p['pair'])
        arm=p['arm']
        trial=(p['bits'],p['query'],p['first'],p['second'])
        if pair not in range(1024) or pairs.setdefault(pair,trial)!=trial:
            raise ValueError('Unmatched pair')
        if arm not in ('intact','scrambled') or (pair,arm) in results:
            raise ValueError('Arm mismatch')
        if any(len(p[k])!=3 or set(p[k])-set('01') for k in ('z_mask','bits')):
            raise ValueError('Bad bit field')
        if arm=='intact' and p['z_mask']!='000':
            raise ValueError('Unexpected phase flip')
        if (pair,arm,*trial,p['z_mask'])!=expected[i] or meta['seed']!=47001:
            raise ValueError('Schedule does not match the fixed design')
        x = group[p['second']][group[p['first']][int(p['bits'],2)]]
        if p['query'] not in ('0','1','2') or p['target']!=f'{x:03b}'[int(p['query'])]:
            raise ValueError('Wrong target')
        if arm=='intact':
            bits,query,a,b = trial
            target = int(p['target'])
            classical.append(bit_prediction(int(bits,2),group[a],group[b]) == target)
            args = (bits,int(query),[a,b])
            ideal.append(exported_probability(chain_qasm,args,target,3))
        else:
            no_flip_controls += p['z_mask']=='000'
        n0,n1=int(c['n0']),int(c['n1'])
        if min(n0,n1)<0 or n0+n1!=16:
            raise ValueError('Missing or extra shots')
        results[pair,arm]=[n0,n1][int(p['target'])]
    print('Scored',meta['kind'],meta['backend'],'wire',meta['wire'],'from raw counts')
    print(f'{len(pairs):,} input draws, {len(set(pairs.values())):,} distinct cases, '
          f'{no_flip_controls} controls with no flips.')
    print('Same inputs, one weight per pair. Descriptive references, not sample optima:')
    print(f'  Fixed bit rule: {sum(classical)}/{len(pairs)} = {mean(classical):.6%}')
    print(f'  Fixed ideal circuit, expected: {mean(ideal):.6%}')
    for arm in ('intact','scrambled'):
        wins=sum(results[k,arm] for k in range(1024))
        if meta['wins'][arm]!=wins:
            raise ValueError('Summary discrepancy')
        print(f'{arm}: {wins}/16384 = {wins/16384:.6%}')
    diffs=[(results[k,'intact']-results[k,'scrambled'])/16 for k in range(1024)]
    print(f'Paired difference {100*mean(diffs):.4f} pp, empirical SE {100*stdev(diffs)/32:.4f} pp.')
    print('SE treats 1,024 input pairs as independent. The public schedule cannot test the communication bound.')


if __name__=='__main__':
    read(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/'data/aer')
