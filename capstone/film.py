"""Time the capstone to the observer clock in the published capture."""
import argparse
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile

from capstone.verify import replay
from flight.verify import peer
from host.film import (Film, BOOK, DIM, GOLD, GREY, INK, LINE, MINT, MONO,
                       NIGHT, PANEL, PAPER, SANS, TEAL, WHITE, clock)


def compose(folder):
    replay(folder)
    obs=json.loads((folder/"observer.json").read_text())
    frames=json.loads((folder/"native.json").read_text())["frames"]
    port,_,_,_=peer((folder/"peer.log").read_text())
    f=Film()
    f.section(0,5,"theseus    /    the 100th handoff")
    f.text(0,5,85,218,145,"100 OS handoffs.",font=BOOK,fade=200)
    f.text(.4,5,85,403,145,"One TCP connection.",TEAL,BOOK,fade=200)
    f.box(0,5,90,709,1740,2,LINE)
    f.text(.75,5,90,767,53,"A running Linux executable outlives its first kernel.",fade=170)
    f.text(.75,5,92,934,34,"x86   /   two builds of a research OS   /   QEMU",GREY,MONO)
    f.section(5,13,"theseus    /    experiment")
    f.text(5,13,86,199,90,"What has to survive?",font=BOOK)
    for i,(label,title,desc) in enumerate([
        ("01","the process","A timer interrupts zpipe while it compresses 128 KiB."),
        ("02","the network","The next kernel inherits both TCP queues."),
        ("03","the handoff","The new kernel clears the old code and control state.")]):
        y=372+174*i
        onset=5+.26*i
        f.box(onset,13,90,y,1740,2,LINE)
        f.text(onset,13,92,y+52,46,label,TEAL,MONO)
        f.text(onset,13,206,y+48,50,title,INK,SANS,True)
        f.text(onset,13,652,y+51,44,desc)
    f.text(5.9,13,90,940,38,"Each switch replaces the kernel, its read-only root and its init program.",GREY)
    a=13
    b=a+math.ceil(obs["duration_us"]/1e6)+2
    f.section(a,b,"theseus    /    monitor replay    /    1× speed",True)
    for x,label in [(90,"completed swaps"),(694,"active OS"),(1300,"linux tcp port")]:
        f.text(a,b,x,195,36,label,DIM,MONO)
    f.box(a,b,90,420,1740,318,PANEL)
    for y,label in [(455,"cpu sample"),(523,"native frame"),(591,"tcp queues"),(659,"slot check")]:
        f.text(a,b,126,y,37,label,DIM,MONO)
    intro=a+obs["samples"][0][0]/1e6
    f.text(a,intro,90,267,61,"waiting for the first CPU sample",DIM)
    f.text(a,b,90,967,30,"Sample times include link delays, retries and monitor reads.",DIM,MONO)
    f.text(a,b,91,782,34,"each bar marks one accepted handoff",DIM,MONO)
    start=obs["samples"]
    for i,s in enumerate(start):
        t=a+s[0]/1e6
        stop=a+start[i+1][0]/1e6 if i<100 else b
        col=MINT if s[2]=="alpha" else GOLD
        f.text(t,stop,84,246,117,f"{i:03d}",WHITE,MONO)
        f.text(t,stop,689,237,111,s[2],col,SANS,True)
        if i:
            f.text(t,stop,1293,246,117,str(port),WHITE,MONO)
        else:
            f.text(t,stop,1297,286,54,"connecting",DIM)
        f.text(t,stop,521,455,37,f"pc 0x{s[3]:08x}    ring 0    paging "+("on" if s[5]>>31 else "off"),col,MONO)
        if i:
            data=bytes.fromhex(frames[i-1][2])
            pc,_,_,sp=struct.unpack_from("<4I",data,400)
            _,tx,rx=struct.unpack_from("<III",data,248)
            frame=f"pc 0x{pc:08x}    sp 0x{sp:08x}"
            queue=f"{tx} bytes unacknowledged  /  {rx} bytes queued"
            f.box(t,b,90+(i-1)*17.5,861,13,58,col,3)
        else:
            frame,queue="before the first timer interrupt","waiting for the Linux client"
        f.text(t,stop,521,523,37,frame,WHITE,MONO)
        f.text(t,stop,521,591,37,queue,WHITE,MONO)
        f.text(t,stop,521,659,37,"active code matched  /  other 128 KiB zero",col,MONO)
    clock(f,a,b,obs["duration_us"]/1e6,1)
    a,b=b,b+8
    f.section(a,b,"theseus    /    fault injection")
    f.text(a,b,88,204,90,"Three failed transfers. Three recoveries.",font=BOOK)
    f.text(a,b,90,352,45,"The outgoing kernel stays available until the candidate passes its checks.",GREY)
    f.box(a,b,90,484,1740,330,NIGHT)
    log=(folder/"host.log").read_text().splitlines()
    rejects=[x for x in log if x.startswith("rollback ")]
    for i,reason in enumerate(("invalid instruction","timer expired during a stall","altered handoff record")):
        y=531+i*96
        f.text(a,b,134,y,42,reason,WHITE,MONO)
        f.text(a+.25*i,b,1030,y,42,rejects[i],MINT,MONO,fade=170)
    f.text(a,b,90,899,44,"The link also dropped five server packets and three client packets. All were retried.")
    a,b=b,b+8
    f.section(a,b,"theseus    /    independent checks")
    f.text(a,b,86,200,91,"The same result, byte for byte.",font=BOOK)
    for i,(x,y) in enumerate([("131,118 bytes","The complete zpipe output matched the Linux run."),
                                ("4,003 steps","The reference computation reached its final state."),
                                ("101 reports","One handshake. No reconnect, reset or close.")]):
        f.box(a,b,90,378+157*i,1740,2,LINE)
        f.text(a,b,90,422+157*i,51,x,TEAL,MONO)
        f.text(a,b,690,424+157*i,45,y)
    f.text(a,b,90,916,42,"The virtual machine never rebooted. The physical host stayed in place.",GREY)
    a,b=b,b+8
    f.box(a,b,0,0,1920,1080,PAPER,0)
    f.text(a,b,92,177,104,"“The operating system is a",INK,BOOK,fade=220)
    f.text(a,b,92,316,104,"temporary condition of a",INK,BOOK,fade=220)
    f.text(a,b,92,455,104,"computation’s existence.”",INK,BOOK,fade=220)
    f.brand(a,b,154,812,60,INK)
    f.text(a,b,1830,962,33,"github.com/freecomputation/theseus",GREY,MONO,right=True)
    return f,b


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    out=p.parse_args().output.resolve()
    film,length=compose(Path("capstone/results"))
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,"trace.ass").write_text("".join(film.lines))
        subprocess.run(["ffmpeg","-v","error","-n","-filter_threads","1","-f","lavfi","-i",
                        f"color=c=black:s=1920x1080:r=15:d={length}","-vf","ass=trace.ass",
                        "-c:v","libx264","-threads","4","-preset","veryfast","-crf","17",
                        "-pix_fmt","yuv420p","-colorspace","bt709","-color_primaries","bt709",
                        "-color_trc","bt709","-movflags","+faststart","-metadata",
                        "title=theseus | the 100th handoff","-metadata","artist=freecomputation",
                        out],cwd=tmp,check=True)
