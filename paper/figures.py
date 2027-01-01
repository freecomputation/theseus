"""Build the two paper figures with ReportLab and the verified CSV."""
from pathlib import Path
import csv
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor as color

ink, teal, muted, rule = map(color, ['#162D43','#006A66','#425769','#C8D3D7'])


def label(c, x, y, text, size=9, bold=False, right=False, shade=ink):
    c.setFillColor(shade)
    c.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
    (c.drawRightString if right else c.drawString)(x, y, text)


def line(c, x1, y1, x2, y2, shade=rule, width=.5):
    c.setLineWidth(width)
    c.setStrokeColor(shade)
    c.line(x1, y1, x2, y2)


def chart():
    source = Path('../exchange/widths.csv')
    if not source.is_file():
        source = Path('exchange/widths.csv')
    rows = list(csv.DictReader(source.read_text().splitlines()))
    c = Canvas('widths.pdf', pagesize=(448, 207), invariant=1)
    c.setTitle('Residual width by handoff')
    label(c,0,195,'RESIDUAL WIDTH IN BITS',8,True,shade=teal)
    label(c,447,195,'TOTAL',8,True,True,teal)
    for z,name in enumerate(['reference','stress','sweep']):
        base = 142-56*z
        label(c,0,base+14,name.title(),9,True)
        seq = [int(r['width']) for r in rows if r['trace']==name]
        assert len(seq)==100
        for k in [0,16,32]:
            y = base + k*1.25
            line(c,78,y,394,y)
            label(c,73,y-2.5,str(k),7,False,True,muted)
        for i,k in enumerate(seq):
            c.setFillColor(teal if z!=1 else ink)
            c.rect(78.2+i*3.16,base,2.7,k*1.25,stroke=0,fill=1)
        label(c,447,base+14,f'{sum(seq):,}',10,True,True)
    for i in (1,25,50,75,100):
        label(c,78+(i-.5)*3.16-2*len(str(i)),18,str(i),8,shade=muted)
    label(c,209,3,'Handoff number',8,shade=muted)
    c.save()


def ring():
    c = Canvas('ring.pdf', pagesize=(448,128),invariant=1)
    c.setTitle('Placement and reuse of a residual')
    label(c,0,116,'CIRCULAR PLACEMENT',8,True,shade=teal)
    label(c,448,116,'Example with start 28 and width 9',9,False,True)
    for i in (0,4,8,16,24,28,31):
        label(c,95+i*11-len(str(i))*2,95,str(i),8,shade=muted)
    for j,word in enumerate(('Free','Published','Retired')):
        base=72-j*24
        label(c,0,base+3,word,9,True)
        for i in range(32):
            x=90+11*i
            active = j==1 and (i<5 or i>=28)
            c.setFillColor(teal if active else color('#E4EBED'))
            c.rect(x,base,10,14,stroke=0,fill=1)
            if active:
                label(c,x+3,base+4,str((i-28)%32),7,True,shade=color('#FFFFFF'))
    label(c,90,5,'Numbers inside cells give the bit index within the payload.',8,shade=muted)
    c.save()


if __name__ == '__main__':
    chart()
    ring()
