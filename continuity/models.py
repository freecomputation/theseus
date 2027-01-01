"""Generate the small explicit contracts from their executable definitions."""
from pathlib import Path
import json


def shift(m):
    n=1<<m
    side=[s%(n//2) for s in range(2*n)]
    steps=[]
    for s in range(2*n):
        h,p=divmod(s,n)
        head=p>>(m-1)
        row=[]
        for cmd in range(6):
            q=(2*p+cmd)%n if cmd<2 else p
            g=h^int(cmd<3)
            row.append([g*n+q,[head if cmd==3 else 0,h if cmd==3 else 0,
                               int(h and cmd==4+head)]])
        steps.append(row)
    return dict(commands=['PUSH0','PUSH1','MARK','PEEK','TRY0','TRY1'],
                channels=['front','parity','decision'],start=0,steps=steps,
                receivers=[dict(name='F',mask=[0],side=side),
                           dict(name='H',mask=[1],side=[0]*(2*n)),
                           dict(name='A',mask=[2],side=side)])


def ring():
    # Each receiver confuses one adjacent pair of pointer positions.
    return dict(commands=['ADVANCE','READ'],channels=['pointer'],start=0,
                steps=[[[(i+1)%5,[0]],[i,[i]]] for i in range(5)],
                receivers=[dict(name='bank'+str(i),mask=[0],
                                side=[i if p==(i+1)%5 else p for p in range(5)])
                           for i in range(5)])


def path(n):
    recs=[dict(name=f'{a}-{b}',mask=[0],side=[a if i==b else i for i in range(n)])
          for a in range(n) for b in range(a+2,n)]
    recs.append(dict(name='blind',mask=[1],side=[0]*n))
    return dict(commands=[str(i) for i in range(n-1)],channels=['old','zero'],start=0,
                steps=[[[j+s%2,[s,0]] for j in range(n-1)] for s in range(n)],
                receivers=recs)


def signed(d):
    steps=[]
    for i in range(d):
        for b in (0,1):
            targets=[2*((i+1)%d)+b,2*(i^int(i<2))+b,2*i+(b^int(i==0))]
            steps.append([[t,[b,0]] for t in targets])
    return dict(commands=['rotate','swap','flip'],channels=['sign','zero'],start=0,
                steps=steps,receivers=[dict(name='read',mask=[0],side=[s//2 for s in range(2*d)]),
                                       dict(name='blind',mask=[1],side=[0]*(2*d))])


def samples():
    return dict(ring=ring(),shift=shift(3),path4=path(4),path5=path(5),signed=signed(3))

if __name__=='__main__':
    for name,model in samples().items():
        Path(__file__).with_name(name+'.json').write_text(json.dumps(model,indent=2)+'\n')
