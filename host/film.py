"""Render a silent data-driven demonstration from the verified QEMU traces."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import tempfile

from host.verify import verify
from userspace.run import validate

PAPER, INK, GREY = "F8F7F2", "101716", "52605B"
LINE, NIGHT, PANEL = "CBD3CC", "0D1719", "182628"
DIM, WHITE, MINT, GOLD = "AFC4BF", "F5F8F5", "72EDBE", "FFC06B"
TEAL = "02684F"
MONO, SANS, BOOK = "DM Mono", "Inter", "Liberation Serif"
HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Base,Inter,45,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def stamp(t):
    n = round(t*100)
    return f"{n//360000}:{n//6000%60:02}:{n//100%60:02}.{n%100:02}"


def bgr(s):
    return s[4:]+s[2:4]+s[:2]


class Film:
    def __init__(self):
        self.lines = [HEADER]

    def event(self, a, b, layer, tags, body):
        if stamp(a) != stamp(b):
            self.lines.append(f"Dialogue: {layer},{stamp(a)},{stamp(b)},Base,,0,0,0,,"
                              + "{" + tags + "}" + body + "\n")

    def text(self, a, b, x, y, size, body, color=INK, font=SANS, bold=False, fade=0, right=False):
        tags = (rf"\an{9 if right else 7}\pos({x},{y})\fn{font}\fs{size}"
                rf"\b{int(bold)}\c&H{bgr(color)}&\fad({fade},0)")
        self.event(a,b,5,tags,body)

    def shape(self, a, b, points, color, layer=1):
        body = "m "+ " l ".join(f"{round(x)} {round(y)}" for x,y in points)
        self.event(a,b,layer,rf"\an7\pos(0,0)\p1\c&H{bgr(color)}&",body)

    def box(self,a,b,x,y,w,h,col,layer=1):
        self.shape(a,b,[(x,y),(x+w,y),(x+w,y+h),(x,y+h)],col,layer)

    def brand(self,a,b,x,y,r,col):
        def arc(rad,angles):
            return [(x+rad*math.cos(math.radians(i)),y+rad*math.sin(math.radians(i)))
                    for i in angles]
        self.shape(a,b,arc(r,range(12,277,3))+arc(.71*r,range(276,11,-3)),col,3)
        self.shape(a,b,arc(.155*r,range(0,360,8)),col,3)
        self.box(a,b,x+.77*r,y-.81*r,.31*r,.31*r,col,3)
        self.text(a,b,x+round(1.65*r),y-round(.62*r),round(1.15*r),"freecomputation",col,MONO,True)

    def section(self,a,b,label,dark=False):
        bg,fg,rule = (NIGHT,WHITE,"34474A") if dark else (PAPER,INK,LINE)
        self.box(a,b,0,0,1920,1080,bg,0)
        self.brand(a,b,119,83,32,fg)
        self.text(a,b,1830,63,34,label,fg,MONO,right=True)
        self.box(a,b,88,146,1744,2,rule)


def intro(f):
    f.section(0,5,"theseus   /   x86")
    f.text(0,5,83,240,145,"Five OS handoffs.",font=BOOK,fade=230)
    f.text(.45,5,83,411,145,"One TCP connection.",TEAL,BOOK,fade=275)
    f.box(0,5,90,732,1740,2,LINE)
    f.text(.85,5,89,785,51,"A new kernel, root filesystem and init take over without a VM reboot.",fade=240)
    f.text(.85,5,92,935,35,"qemu   /   i386 protected mode   /   recorded experiment",GREY,MONO)
    f.section(5,12,"theseus   /   test setup")
    f.text(5,12,86,196,89,"Two minimal systems. One machine.",font=BOOK)
    f.box(5,12,90,361,1070,428,NIGHT)
    f.text(5,12,132,394,35,"01   /   x86 machine under test",DIM,MONO)
    for i,(name,addr,mode,col) in enumerate([("alpha","0x00200000","paging off",MINT),
                                            ("beta","0x00400000","paging on",GOLD)]):
        x = 134+500*i
        f.text(5.1+i*.35,12,x,473,84,name,col,SANS,True,200)
        f.text(5.1+i*.35,12,x,586,44,addr,WHITE,MONO)
        f.text(5.1+i*.35,12,x,659,44,mode,DIM)
    f.box(5,12,1184,361,646,428,"E3ECE6")
    f.text(5,12,1223,394,35,"02   /   separate vm",TEAL,MONO)
    f.text(5.55,12,1223,473,73,"linux client",INK,SANS,True,200)
    f.text(5.55,12,1223,586,43,"One socket stays open.",INK)
    f.text(5.55,12,1223,659,43,"New input each round.",INK)
    f.text(5.8,12,89,860,47,"Each build has its own kernel and init. Two workload tasks carry over.",fade=220)
    f.text(5.8,12,89,936,43,"Watch the CPU address, the step count and the client port.",GREY,fade=220)


def walkthrough(f, events):
    start, end = 12, 46
    f.section(start,end,"theseus   /   recorded data   /   0.5× speed",True)
    rows = lambda prefix: [(start+us/500000,line) for us,src,line in events if line.startswith(prefix)]
    ids = rows("kernel ")
    peer = rows("witness-connected ")[0]
    client,server = peer[1].split()[1:]
    samples = rows("sample ")
    tasks = rows("tasks ")
    inits = rows("init ")
    reports = rows("witness-rx ")
    captions = [
        ("alpha starts both user tasks.", "The Linux client sends the first challenge over TCP."),
        ("beta takes over at 4 MiB.", "Paging turns on. The previous 128 KiB runtime slot is cleared."),
        ("alpha returns with a fresh init.", "Its init runs the computation first. The TCP port stays the same."),
        ("beta reverses the task order.", "The stream task runs first with its accumulator still on its stack."),
        ("alpha runs 777 more steps.", "The monitor checks the kernel, the init code and the empty slot."),
        ("beta finishes the computation.", "The sixth reply arrives on the original TCP connection.")
    ]
    f.text(start,end,90,196,32,"kernel + init   /   cpu",DIM,MONO)
    f.text(start,end,725,196,32,"user task   /   ccm",DIM,MONO)
    f.text(start,end,1333,196,32,"linux   /   tcp port",DIM,MONO)
    f.box(start,end,90,453,1740,244,PANEL)
    for y,label in [(490,"qemu"),(555,"host"),(620,"linux")]:
        f.text(start,end,128,y,36,label,DIM,MONO)
    f.text(peer[0],end,1329,241,103,client.split(":")[-1],WHITE,MONO)
    f.text(peer[0],end,1333,367,38,"server "+server,DIM,MONO)
    f.text(start,ids[0][0],90,256,65,"starting",DIM)
    f.text(start,peer[0],1333,259,64,"connecting",DIM)
    f.text(start,tasks[0][0],725,259,64,"waiting",DIM)
    f.text(start,samples[0][0],329,490,36,"waiting for the first report",DIM,MONO)
    f.text(start,tasks[0][0],329,555,36,"loading the first kernel and root",DIM,MONO)
    f.text(start,peer[0],329,620,36,"opening the TCP connection",DIM,MONO)
    f.text(peer[0],reports[0][0],329,620,36,peer[1],WHITE,MONO)
    f.text(start,samples[0][0],90,823,56,"One boot. No snapshot restore.",WHITE,SANS,True)
    f.text(start,samples[0][0],90,915,43,"The monitor checks the CPU and both memory slots after each report.",DIM)
    for i, (t,line) in enumerate(ids):
        name = line.split()[1]
        c = MINT if name == "alpha" else GOLD
        until = ids[i+1][0] if i < 5 else end
        q,sample = samples[i]
        task,detail = tasks[i]
        rx,receipt = reports[i]
        pc = sample.split()[2].split("=")[1]
        pg = int(sample.split()[4].split("=")[1],16) >> 31
        steps = int(detail.split()[3])
        f.text(t,until,86,233,105,name,c,SANS,True,100)
        f.text(q,until,90,367,38,f"pc 0x{pc}  /  ring 0",DIM,MONO)
        f.text(task,until,718,241,103,f"{steps:,}",WHITE,MONO)
        f.text(task,until,725,367,38,"of 4,003 steps",DIM,MONO)
        if i:
            f.text(t,q,329,490,36,"sampling the new image…",DIM,MONO)
        key = inits[i][1].split()[-1][:10]
        status = "  ".join(sample.split()[6:])
        f.text(q,until,329,490,36,f"paging {'on ' if pg else 'off'}  {status}  root {key}…",c,MONO)
        f.text(task,until,329,555,36,detail,WHITE,MONO)
        f.text(rx,until,329,620,36,receipt[:50]+"…",WHITE,MONO)
        for j in range(6):
            x=90+292*j
            f.box(t,until,x,750,280,7,(MINT if j%2==0 else GOLD) if j<=i else "34474A")
        next_q = ids[i+1][0] if i<5 else end
        f.text(t if i else q,next_q,90,823,56,captions[i][0],WHITE,SANS,True,125)
        f.text(t if i else q,next_q,90,915,43,captions[i][1],DIM,fade=125)
    for i in range(6):
        f.text(start,end,90+292*i,708,30,f"0{i+1} "+("alpha" if i%2==0 else "beta"),DIM,MONO)


def clock(f, start, end, seconds, speed):
    # The same observer clock drives the cursor, caption and log renderer.
    for i in range(int(seconds*10)+1):
        t = start+i/10/speed
        last = i == int(seconds*10)
        f.text(t,end if last else t+.1/speed,1830,1021,29,
               f"t + {i/10:04.1f} s",DIM,MONO,right=True)
    f.event(start,start+seconds/speed,3,rf"\an7\move(0,1069,1920,1069)\p1\c&H{bgr(MINT)}&",
            "m -1920 0 l 0 0 0 11 -1920 11")
    f.box(start+seconds/speed,end,0,1069,1920,11,MINT)


def console(f,events):
    a,b = 46,65
    f.section(a,b,"theseus   /   same run   /   1× speed",True)
    f.text(a,b,90,190,49,"Serial output and monitor samples",WHITE,SANS,True)
    for x,label in ((90,"seconds"),(260,"source"),(431,"event")):
        f.text(a,b,x,269,33,label,DIM,MONO)
    f.box(a,b,90,316,1740,2,"34474A")
    colors = {"host":WHITE, "linux":MINT, "qmp":GOLD}
    for i,(us,src,line) in enumerate(events):
        start = a+us/1e6
        stop = a+events[i+1][0]/1e6 if i+1 < len(events) else b
        for j,(tick,source,msg) in enumerate(events[max(0,i-11):i+1]):
            y = 340+51*j
            f.text(start,stop,90,y,34,f"{tick/1e6:7.3f}",DIM,MONO)
            f.text(start,stop,260,y,34,source,colors[source],MONO)
            shown = msg if len(msg) <= 77 else msg[:75]+"…"
            f.text(start,stop,431,y,34,shown,colors[source],MONO)
    f.text(a,b,90,966,31,"Observer timestamps include pauses for inspection. Long lines are shortened.",DIM)
    clock(f,a,b,events[-1][0]/1e6,1)


def finish(f,events,roots,tip):
    a,b = 65,72
    f.section(a,b,"theseus   /   verification")
    f.text(a,b,88,196,90,"Did the connection survive?",font=BOOK)
    for i,(number,label) in enumerate([("1","TCP handshake"),("6","reports received"),("0","VM resets")]):
        x=90+587*i
        f.text(a+i*.18,b,x,340,151,number,TEAL,MONO,fade=150)
        f.text(a+i*.18,b,x,517,45,label,INK,SANS,True)
    f.box(a,b,90,652,1740,212,NIGHT)
    for i,(prefix,col) in enumerate([("witness-wire",MINT),("status ",GOLD)]):
        _,src,line=next(e for e in events if e[2].startswith(prefix))
        f.text(a,b,128,690+i*78,41,src,col,MONO)
        f.text(a,b,360,690+i*78,41,line,WHITE,MONO)
    f.text(a,b,90,931,43,"Every report matched the independent computation and input replay.",GREY)
    a,b = b,80
    f.section(a,b,"theseus   /   separate linux vm trial")
    f.text(a,b,87,190,85,"A new root filesystem and init.",font=BOOK)
    f.text(a,b,90,325,46,"The Linux kernel stayed in place. A TCP record waited in the receive queue.",GREY)
    for i,label in enumerate(["before   /   busybox", "after   /   dash"]):
        x=90+i*885
        f.box(a,b,x,468,855,348,NIGHT)
        f.text(a,b,x+36,501,37,label,[MINT,GOLD][i],MONO)
        for j,prefix in enumerate([("root a ","root b "),("worker 3 ","worker 4 "),("established ","established ")]):
            matches=[s for s in roots.splitlines() if s.startswith(prefix[i])]
            msg=matches[i if j==2 else 0].split(" boot=")[0]
            f.text(a,b,x+36,583+j*65,35,msg,WHITE,MONO)
    f.text(a,b,90,893,43,"The worker kept its PID. The same socket held 136 unread bytes across the switch.")
    f.text(a,b,90,982,31,"source   /   userspace/run-a.log",GREY,MONO)
    a,b = b,88
    f.section(a,b,"theseus   /   scope and reproduction")
    f.text(a,b,87,207,93,"The physical host stayed in place.",font=BOOK)
    f.text(a,b,90,378,50,"The swaps ran inside QEMU with two builds of a minimal research OS.",GREY)
    f.text(a,b,90,463,50,"Both use the same handoff format and pause two cooperative tasks.",GREY)
    f.box(a,b,90,615,1740,2,LINE)
    f.text(a,b,90,680,51,"make host-replay",TEAL,MONO)
    f.text(a,b,765,681,46,"Check the recorded events locally.")
    f.text(a,b,90,777,51,"make host-swap",TEAL,MONO)
    f.text(a,b,765,778,46,"Run the VM test and reject a corrupt image.")
    f.text(a,b,90,953,45,"github.com/freecomputation/theseus",INK,MONO,True)
    f.text(a,b,1830,960,31,"capture sha256   "+tip[:14],GREY,MONO,right=True)
    return b


def render(out):
    # This edit is specifically timed for the published observer trace.
    raw = Path("host/results.json").read_bytes()
    data = json.loads(raw)
    print(verify(data))
    events = data["events"]
    if not 14 <= events[-1][0]/1e6 < 16:
        raise ValueError("retime the edit for a different capture")
    roots = Path("userspace/run-a.log").read_text()
    validate(roots)
    f = Film()
    intro(f)
    walkthrough(f,events)
    clock(f,12,46,events[-1][0]/1e6,.5)
    console(f,events)
    length = finish(f,events,roots,sha256(raw).hexdigest())
    with tempfile.TemporaryDirectory() as d:
        Path(d,"trace.ass").write_text("".join(f.lines),encoding="utf-8")
        subprocess.run(["ffmpeg","-v","error","-n","-filter_threads","1","-f","lavfi","-i",
                        f"color=c=black:s=1920x1080:r=24:d={length}",
                        "-vf","ass=trace.ass","-c:v","libx264","-threads","4",
                        "-crf","16","-preset","veryfast","-pix_fmt","yuv420p",
                        "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709",
                        "-movflags","+faststart","-metadata","title=theseus | five OS handoffs",
                        "-metadata","artist=freecomputation",out.resolve()],cwd=d,check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    render(parser.parse_args().output)
