"""Generate the four-page research note with ReportLab 4.4.10."""
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

c=Canvas(str(Path(__file__).with_name('Theseus-Closing.pdf')),pagesize=(612,792),invariant=1)
c.setTitle('What survives replacement? | Theseus, Experiment 49')
c.setAuthor('Free Computation')
c.setSubject('Exact service recovery under process failure')
ink,grey,blue,rule='#131C21','#48555B','#154968','#A8B6BD'
L,R=54,558
repo='https://github.com/freecomputation/theseus/'
site='https://freecomputation.org/closing.html'


def text(x,y,t,font='Times-Roman',size=12,col=ink,right=False):
    c.setFont(font,size)
    c.setFillColor(HexColor(col))
    (c.drawRightString if right else c.drawString)(x,y,t)


def line(y,w=.6,color=rule):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(w)
    c.line(L,y,R,y)


def start(section,title,sub):
    global y
    text(L,750,'FREE COMPUTATION     /     THESEUS', 'Helvetica-Bold',9,blue)
    text(R,750,'EXPERIMENT 49     /     1 JANUARY 2027','Helvetica',9,grey,True)
    line(739,1,blue)
    text(L,709,section.upper(),'Helvetica-Bold',9.2,blue)
    text(L,669,title,'Times-Bold',29)
    text(L,644,sub,'Times-Italic',14,grey)
    y=623


def end(label,url):
    print(c.getPageNumber(),'remaining',round(y-63))
    if y<60: raise ValueError('page too long')
    line(55)
    text(L,36,label,'Helvetica',9.3,blue)
    c.linkURL(url,(L,29,470,52),relative=0)
    text(R,36,f'{c.getPageNumber()}  /  4','Helvetica-Bold',9,grey,True)
    c.showPage()


def para(s,size=12.4,leading=16.35,after=8):
    global y
    p=Paragraph(s,ParagraphStyle('para',fontName='Times-Roman',fontSize=size,
                leading=leading,textColor=HexColor(ink),allowWidows=0))
    _,h=p.wrap(R-L,700)
    y-=h
    p.drawOn(c,L,y)
    y-=after


def heading(t):
    global y
    y-=19
    text(L,y,t,'Times-Bold',16)
    y-=8


def table(widths,rows):
    global y
    y-=5
    for i,row in enumerate(rows):
        line(y)
        x=L
        for j,(w,t) in enumerate(zip(widths,row)):
            font='Helvetica-Bold' if i==0 else 'Times-Roman'
            size=9.4 if i==0 else 11.7
            if c.stringWidth(t,font,size)>w-5: raise ValueError(t)
            text(x+1,y-15,t,font,size,blue if i==0 else ink)
            x+=w
        y-=22
    line(y)
    y-=10


def link(path,name):
    return '<link href="'+path+'" color="'+blue+'"><u>'+name+'</u></link>'


start('01   /   Closing report','What survives replacement?',
      'Exact continuation of a bounded service with a visible device effect')
para('<b>Result.</b> In the Theseus service, a successor can report the last completed request, preserve one visible device bit and continue through halt from 43 logical bits. A separate rule governs who can commit a change. If an earlier attempt might still take effect, even a correct description of the computation can leave recovery unsafe.')
heading('One request, two possible pasts')
para('A worker receives a request to increment an external counter. It disappears before acknowledging the request. The replacement knows the input. It cannot inspect the counter or obtain a receipt. Every retry increments unconditionally.')
table([192,154,158],[['State when the worker dies','Retry once','Skip the request'],
 ['Before the increment','1 increment, correct','0 increments, missing'],
 ['After the increment','2 increments, duplicate','1 increment, correct']])
para('The replacement sees the same evidence in both cases. Either decision fails in one case. Any fixed number of additional increments leaves the two totals one apart. Waiting forever breaks the promise to finish. A device that recognizes duplicates changes the available decisions.')
heading('A criterion for closing a test')
para('First specify what can be observed, including status, output effects and halt. For a deterministic task, any two histories with identical surviving evidence must require identical observations for every common future input. Otherwise a separating input proves that evidence insufficient.')
para('Then check the recovery operations. From every set of histories the successor cannot distinguish, a single available procedure must keep the observations correct, finish under the stated progress assumptions and leave that condition true again. The finite-model proof is in the accompanying technical record.')
para('<b>Scope.</b> Theseus tests a specified computation, cooperating processes and a surviving commit service. Physical power loss, live replacement of an arbitrary machine and universal identity of computations remain outside the result.',11.8,15)
end('Free Computation    /    Read the interactive report',site)

start('02   /   Information','Why the extra bit is necessary',
      'A pair of histories that no application report can separate at the handoff')
para('A request supplies a 32-bit word x and a command bit b. The program rotates its 32-bit stream left by five and XORs it with x plus the prior request count g, modulo 2<super>32</super>. The cursor advances by 1 + b on an eight-position ring. Arithmetic registers follow a fixed schedule. The device toggles for each odd input word. All four quantities start at zero.')
heading('Two concrete histories')
para('Set both command bits to zero. In the second history the first stream difference rotates into position five. The second addend is 33 instead of 1, exactly cancelling the difference.')
table([114,105,94,89,102],[['Input words','First stream','Final stream','Cursor','Device'],
 ['0, 0','0','1','2','0'],['1, 32','1','1','2','1']])
para('At the second cut both complete application reports agree. Every common continuation also gives the same application reports. The devices still disagree. A successor asked for status before it sees any further input has to distinguish these cases.')
heading('Counting the distinctions')
para('After g requests, min(g + 1, 8) cursors are reachable. The final input word can produce any stream independently of the command bits. At the first cut the device is determined by the low stream bit. At every later cut both device values are possible for any given stream and cursor.')
para('To see this, reverse the low bit of the first word and XOR the second addend with 32 before solving for the second word. Its parity is unchanged. The stream differences cancel, the device difference remains, and any further common commands preserve this relation.')
para('Across the 100 active cuts there are 779 cursor choices in total. Subtracting the two redundant choices at the first cut gives (2 × 779 – 2) × 2<super>32</super> = <b>6,682,969,112,576</b> states. Adding READY and the terminal receipts gives 6,751,688,589,313. Each has a unique status. Both counts exceed 2<super>42</super> and fit into 2<super>43</super>.')
para('The index of the generation, cursor and stream, followed by the device bit, attains that width. A six-byte file stores the code with five padding bits. There is no extra history log in that file.',11.8,15)
end('Proof, assumptions and state counts    /    criterion.md',repo+'blob/main/closing/criterion.md')

start('03   /   Execution','What happens when the writer dies?',
      'Each fault occurs at a named operation in the publisher, before acknowledgement.')
para('One client keeps a single outstanding immutable request. The guest proposes a transition. A publisher takes an exclusive lock on the store directory, checks the predecessor and advances the generation by one. A same-directory rename replaces the authoritative record containing both the receipt and the logical device. Every writer must obey this rule.')
para('Each trial kills the publishing process at a specified point. The host reads the six committed bytes, removes the old application directory and provisions another store. A new process reports status before receiving the retry. For the current ID it returns the cached result. For the next ID it can proceed. Older IDs and gaps are refused.')
heading('Recorded QEMU trials')
table([199,69,87,149],[['Point of process death','Paired','Cold','Required response'],
 ['After staging, before rename','202','6','Commit missing request'],
 ['After rename, before directory sync','202','6','Return existing receipt'],
 ['After sync, before acknowledgement','202','6','Return existing receipt']])
para('The paired cases cover all 101 requests, both kernel directions and all three failure points. In the 18 cold cases, at requests 1, 67 and 101, the source VM also exited before the destination started. The host kernel and filesystem remained live throughout. At halt no further guest step is required.')
para('Separate tests sent two publishers into contention for each of the 101 IDs. Exactly one won every time. The first archive also includes 90 cases checking the two histories and single-bit changes on both implementations. The first 624 failures, 101 races and 90 checks give 815 cases in total.')
heading('A handoff between separate jobs')
para('For 12 random prefixes the sender constructed partners with identical application state and opposite device bits. After shuffling the 24 records, it exported exactly 144 application bytes. A second job rebuilt the two guests and consumed those bytes. It reported each status before generating a new suffix. The auditor reconstructed all 1,086 prefix and 1,338 suffix requests from the original archive.')
para('The receiving job required no live source, old guest memory or replay of the prefix. The artifact service delivered the ordered bytes. A separate audit retained both transcripts.',11.8,15)
end('Trial definitions and reproduction    /    testing.md',repo+'blob/main/closing/testing.md')

start('04   /   Limits','Where the evidence ends',
      'A statement of what was removed, what remained and what would invalidate the result')
para('The committed application state can be represented exactly in 43 bits under this contract. The implementation also relies on a fixed program, trusted computation, a single store, cooperative locking, immutable client IDs, available retry input and time to recover. Counting the record does not measure all the resources needed to run the system.')
heading('Attempts to break the claim')
para('<b>Remove the commit check.</b> An unchecked writer restored an old generation over a newer one. With two independent writable copies of the same record, both accepted the same operation. Neither test required changing the computation.')
para('<b>Change the evidence.</b> A one-bit change produced a different legal device value. The codec cannot detect every corrupted record. A changed payload with the same ID returned the previous reply. The client must keep the original request immutable.')
para('<b>Separate the effect.</b> Saving an independent receipt before an effect can record an action that never occurred. Saving it afterwards can hide a completed action. The reduced model checks both orders, including the failures between writes. A real external device needs its own enforceable recovery protocol.')
heading('What ran on each platform')
para('QEMU ran the Theseus kernel and Linux. Separate hosted x86-64 and Arm64 Linux jobs ran native Rust and C processes. All 815 cases agreed after allowing the identity of the winning writer to vary. Both architectures also reproduced an earlier 36,230-exchange serial trace over pseudo-terminals.')
para('<b>Physical validation remains open.</b> The hosted environments were virtual machines. There was no connected physical test target. No kernel transition on bare metal or loss of power was observed. The published bench procedure states what would count as evidence.')
heading('Sources and reproducibility')
para(link(repo+'tree/main/closing','Source and archived records')+'   /   '+link(repo+'actions/runs/53234114118','First QEMU run')+'   /   '+link(repo+'actions/runs/53234645063','Independent repeat')+'   /   '+link(repo+'blob/main/closing/ledger.md','Earlier trials'),11.6,15,5)
para('See '+link('https://people.eecs.berkeley.edu/~newton/Classes/CS150sp98/lectures/week8_1/week8_1.pdf','Newton and Pister, machine equivalence')+' and '+link('https://web.stanford.edu/~ouster/cgi-bin/papers/rifl.pdf','Lee et al., completion records')+'.',11.6,15)
end('Physical bench procedure    /    closing/metal',repo+'tree/main/closing/metal')
c.save()
