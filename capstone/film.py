"""Play a theseus Bash asciicast in black on white. No command execution."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from host.film import HEADER, stamp

# The recorder runs Bash without line editing. Its only terminal escape
# sequences come from clear. Fail closed on other terminal controls.
TOKEN = re.compile(r"\x1b\[(?:H|2J|3J)|[\r\n]|[^\x00-\x1f\x7f]")


def screens(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    cols,rows = header["width"],header["height"]
    if header["version"] != 2 or (cols,rows) != (88,22):
        raise ValueError("expected a theseus 88x22 asciicast v2 recording")
    grid = [[" "]*cols for _ in range(rows)]
    x = y = 0
    last = 0
    pending = ""
    for event in lines[1:]:
        t,stream,raw = json.loads(event)
        if not last<=t<1800 or stream != "o":
            raise ValueError("expected chronological terminal output only")
        last = t
        pending += raw
        i = 0
        while i<len(pending):
            m = TOKEN.match(pending,i)
            if not m:
                if pending[i]=="\x1b" and len(pending)-i<4:
                    break
                raise ValueError("unsupported terminal control")
            c = m[0]
            i = m.end()
            if c=="\x1b[H":
                x=y=0
            elif c=="\x1b[2J":
                grid=[[" "]*cols for _ in range(rows)]
            elif c=="\x1b[3J":
                continue
            elif c=="\r":
                x=0
            elif c=="\n":
                y+=1
            else:
                if c in "{}\\":
                    raise ValueError("unsupported text markup")
                if x==cols:
                    x=0
                    y+=1
                if y==rows:
                    grid.pop(0)
                    grid.append([" "]*cols)
                    y-=1
                grid[y][x]=c
                x+=1
            if y==rows:
                grid.pop(0)
                grid.append([" "]*cols)
                y-=1
        pending=pending[i:]
        yield t, ["".join(row).rstrip() for row in grid], x, y
    if pending:
        raise ValueError("partial control sequence")


def compose(path):
    states = list(screens(path))
    out=[HEADER]
    duration=math.ceil(states[-1][0]+6)
    for index,(start,rows,x,y) in enumerate(states):
        end=states[index+1][0] if index+1<len(states) else duration
        if stamp(start)==stamp(end):
            continue
        for i,line in enumerate(rows):
            if i==y and x<88:
                line=line.ljust(x)+"▏"
            if not line:
                continue
            text=line.replace(" ",r"\h")
            layout=rf"{{\an7\pos(65,{36+i*45})\fnDM Mono\fs43\c&H000000&}}"
            out.append(f"Dialogue: 0,{stamp(start)},{stamp(end)},Base,,0,0,0,,{layout}{text}\n")
    return "".join(out), duration


def render(path, out, compact):
    content,duration=compose(path)
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,"session.ass").write_text(content,encoding="utf-8")
        size="1280x720" if compact else "1920x1080"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-filter_threads","1",
                        "-f","lavfi","-i",f"color=white:s={size}:r=10:d={duration}",
                        "-vf","ass=session.ass","-c:v","libx264","-threads","4",
                        "-preset","veryfast","-crf","16","-pix_fmt","yuv420p",
                        "-movflags","+faststart","-metadata","artist=freecomputation",
                        "-metadata","title=theseus | live QEMU terminal session",
                        out.resolve()],cwd=tmp,check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("output",type=Path)
    p.add_argument("--cast",type=Path,default=Path("demo/results/theseus.cast"))
    p.add_argument("--compact",action="store_true")
    args=p.parse_args()
    render(args.cast,args.output,args.compact)
