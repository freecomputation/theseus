"""Replay the integrated trial. No captured machine code is executed."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import zlib

from flight import verify as flight
from native.fixture import source
from native.reference import check_filter, REFERENCE_ELF
from relay.verify import check, Mismatch


def inspect(host, client, data, elf, payload=False):
    lines = host.splitlines()
    port, requests, reports, _ = flight.peer(client)
    initial, final = check_filter(lines, elf)
    result = zlib.compress(source())
    check(data["elf"] == elf and data["input"] == sha256(source()).hexdigest() and
          data["output"] == sha256(result).hexdigest() and
          data["compared_bytes"] == len(result), "linux comparison")
    frames = data["frames"]
    check(len(frames)==100,"preemption count")
    # The flight verifier independently checks the complete serial
    # protocol. Check the exact order of the extra CPU and recovery events.
    events = [x for x in lines if not x.startswith(("kernel ","host-ready","retired ",
              "init ","tasks ","ccm ","sent ","queues ","host-complete"))]
    # Neither filtered stream alone proves that retirement happened before
    # resuming, or that the report followed the corresponding interruption.
    order = ["loader","kernel","host-ready","init"]
    if payload:
        order.append("timer")
    order.append("native-start")
    for g in range(1,101):
        order.extend(["irq0","tasks","ccm","sent","queues","jump"])
        if g<=3:
            order.extend(["reject","rollback","jump"])
        order.extend(["adopt","kernel","retired","init","resume"])
    order.extend(["native-exit","tasks","ccm","sent","queues","host-complete"])
    check([line.partition(" ")[0] for line in lines]==order,"handoff ordering")
    expected = ["loader retired"]
    if payload:
        check(len(data.get("prefixes",[]))==100,"partial stream evidence")
        expected.append("timer after 16384 bytes")
    expected.append(initial)
    pcs = set()
    consumed = emitted = 0
    queues = [x.split() for x in lines if x.startswith("queues ")]
    for g,(epoch,owner,encoded) in enumerate(frames,1):
        base = (4 if g%2 else 2)<<20
        check(epoch==g and owner==base+0x15000,"owner slot")
        state = bytes.fromhex(encoded)
        check(len(state)==460 and sha256(state[:-32]).digest()==state[-32:],"handoff digest")
        completed,step = struct.unpack_from("<II",state)
        check((completed,step)==(g,g*40) and struct.unpack_from("<I",state,56)[0]==g,
              "task progress")
        snd,rcv,local,round_id = struct.unpack_from("<IIHB",state,108)
        check(local==port and round_id==g and state[119:152]==requests[g-1].encode()+b"\0",
              "accepted request")
        check(state[152:184].hex()==reports[g-1][4:],"receipt chain")
        seq,tx,rx,retries=struct.unpack_from("<IIII",state,248)
        check((seq,tx,rcv,rx,retries)==tuple(map(int,queues[g-1][1:])) and
              snd==(seq+tx)&0xffffffff and (tx,rx)==(69,32),"wire cursors")
        check(state[264:333]==(reports[g-1]+"\n").encode() and
              state[333:365]==requests[g].encode(),"unacknowledged or queued payload")
        regs=struct.unpack_from("<15I",state,368)
        pc,cs,flags,sp,ss,reads,writes=regs[8:]
        check(cs==27 and ss==35 and flags&512 and 0x10000<=pc<0x110000
              and 0x10000<=sp<=0x110000,"interrupted user context")
        check(consumed<=reads<=131072 and emitted<=writes<=len(result),"file offsets")
        if payload:
            check(16384<=writes<len(result) and data["prefixes"][g-1]==sha256(result[:writes]).hexdigest(),
                  "in-progress compressed output")
        consumed,emitted=reads,writes
        pcs.add(pc)
        expected.extend([f"irq0 {g} pc {pc} sp {sp}", f"jump {base}"])
        if g<=3:
            vector=(6,32,255)[g-1]
            old="alpha" if g%2 else "beta"
            expected.extend([f"reject {g} vector {vector}",f"rollback {g} to {old}",f"jump {base}"])
        expected.extend([f"adopt {g} owner {owner} attempt {int(g<=3)}",f"resume {g} pc {pc} sp {sp}"])
    check(events==expected+[final],"unexpected CPU or recovery transcript")
    check(len(pcs)>1,"no observed native progress")
    return f"100 timer stops, {len(pcs)} distinct pcs, 3 rollbacks, {len(result)} bytes matched"


def replay(path,elf=REFERENCE_ELF,payload=False):
    path=Path(path)
    host=(path/"host.log").read_text()
    client=(path/"peer.log").read_text()
    obs=json.loads((path/"observer.json").read_text())
    data=json.loads((path/"native.json").read_text())
    check(obs["gated"] and obs["losses"],"required integrated trial settings")
    print(flight.verify(host,client,obs))
    print(inspect(host,client,data,elf,payload))

    def reject(log=host, altered=data):
        try:
            inspect(log,client,altered,elf,payload)
        except (Mismatch,ValueError):
            return
        raise AssertionError("accepted altered capture")

    if payload:
        altered=deepcopy(data)
        altered["prefixes"][49]="0"*64
        reject(altered=altered)
        reject(host.replace("timer after 16384 bytes\n",""))
        print("checked 100 partial outputs, rejected two altered controls")
    for old in ("rollback 1","reject 2","resume 3","irq0 99","loader retired","native-exit"):
        reject(host.replace(old,"missing",1))
    for event,before in (("resume 1 ","retired "),("irq0 1 ","queues "),("adopt 1 ","kernel beta ")):
        lines=host.splitlines()
        src=next(line for line in lines if line.startswith(event))
        dst=next(line for line in lines if line.startswith(before))
        i,j=lines.index(src),lines.index(dst)
        lines[i],lines[j]=lines[j],lines[i]
        reject("\n".join(lines)+"\n")
    # Re-seal after changing each field to check the independent evidence.
    for offset in (0,4,56,108,112,116,118,119,152,248,252,256,260,264,333,
                   400,404,409,412,416,420,424):
        altered=deepcopy(data)
        row=altered["frames"][49]
        raw=bytearray.fromhex(row[2])
        raw[offset] ^= 2 if offset==409 else 1
        if offset in (420,424):
            struct.pack_into("<I",raw,offset,0xffffffff)
        raw[-32:]=sha256(raw[:-32]).digest()
        row[2]=raw.hex()
        reject(altered=altered)
    print("rejected six altered logs, three reorderings and 22 re-sealed state changes")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("path",type=Path)
    parser.add_argument("--payload",action="store_true")
    args=parser.parse_args()
    replay(args.path,payload=args.payload)
