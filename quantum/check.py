#!/usr/bin/env python3
"""Compare the offline records and exercise failure cases without cloud access."""
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def run(*args, fail=False):
    out = subprocess.run([sys.executable,'-B',*args],cwd=HERE,capture_output=True,text=True)
    if (out.returncode==0)==fail:
        raise RuntimeError((args,out.returncode,out.stderr))
    return out.stdout


def match(record, output):
    if (HERE/record).read_text(encoding='utf8')!=output:
        raise RuntimeError('Record changed: '+record)
    print('Matched',record)


def main():
    match('results47.txt',run('theseus_qubit.py')+run('independent.py','--all-qasm')+run('ion.py'))
    match('sample47.txt',run('audit_counts.py'))
    match('examples/two.qasm',run('theseus_qubit.py','--qasm','01','FSR','1'))
    match('examples/three.qasm',run('theseus_qubit.py','--chain-qasm','010','2','SRF','RF'))
    for trial in [('010','3','S'),('01','1','S'),('000','0','J')]:
        run('theseus_qubit.py','--chain-qasm',*trial,fail=True)
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        base=HERE/'data'/'aer'
        for key,value,name in [('row','-1','counts.csv'),('n1','-99','counts.csv'),
                               ('query','3','schedule.csv'),('arm','bad','schedule.csv'),
                               ('z_mask','101','schedule.csv'),('target','2','schedule.csv')]:
            shutil.copytree(base,folder,dirs_exist_ok=True)
            with (base/name).open() as f:
                rows=list(csv.DictReader(f))
            rows[0][key]=value
            with (folder/name).open('w',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            run('audit_counts.py',str(folder),fail=True)
    print('Rejected 3 invalid circuit requests and 6 corrupted records.')


if __name__=='__main__':
    main()
