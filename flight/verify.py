"""Recompute both application streams and the on-wire TCP cursors offline."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from relay.verify import check, portable_states
from .run import ROUNDS, LOSSES, parts

MASK = 0xffffffff


def peer(log):
    lines = log.splitlines()
    if lines[1:2]==["start flight"]:
        del lines[1]
    check(len(lines)==2*ROUNDS+4 and lines[0]=="witness-ready", "peer length")
    m = re.fullmatch(r"witness-connected 192\.0\.2\.2:(\d+) 192\.0\.2\.1:9070",lines[1])
    check(m and 0<int(m[1])<=65535, "connection")
    port = int(m[1])
    check(lines[-2:]==["witness-wire syn=1 synack=1 rst=0 fin=0","witness-pass 101"],"peer wire")
    requests, reports, times = [], [], []
    stream = iter(lines[2:-2])
    for g in range(1,ROUNDS+1):
        if g==1:
            m = re.fullmatch(r"witness-tx hello ([0-9a-f]{32})",next(stream))
            check(m,"opening challenge")
            requests.append(m[1])
        if g<ROUNDS:
            m = re.fullmatch(rf"flight-tx {g+1} ([0-9a-f]{{32}})",next(stream))
            check(m,"request order")
            requests.append(m[1])
        m = re.fullmatch(rf"flight-rx (\d+) ({g:03d}[ab][0-9a-f]{{64}})",next(stream))
        check(m,"report order")
        times.append(int(m[1]))
        reports.append(m[2])
    check(len(set(requests))==ROUNDS and times==sorted(times), "repeated input or clock reversal")
    return port, requests, reports, times


def samples(obs):
    check(type(obs["gated"]) is bool and type(obs["losses"]) is bool,"trial mode")
    check(obs["status"]=="running" and
          not set(obs["qmp_events"]) & {"RESET","STOP","SHUTDOWN"},"machine restart")
    for key in ("images","roots"):
        values = obs[key]
        check(len(values)==len(set(values))==2 and all(re.fullmatch("[0-9a-f]{64}",s)
                                                       for s in values),key)
    generations = list(range(1,ROUNDS+1)) if obs["gated"] else [1,ROUNDS]
    check(len(generations)==len(obs["samples"]),"missing samples")
    last = 0
    for expected,row in zip(generations,obs["samples"]):
        start,g,name,pc,cpl,cr0,cr3,image,retired,end = row
        beta = (g-1)%2
        base = (2+beta*2)<<20
        check(g==expected and name==("alpha","beta")[beta],"sample order")
        check(last<=start<=end<=obs["duration_us"],"sample time")
        check(base<=pc<base+65536 and cpl==0 and cr0&1 and cr0>>31==beta,"execution mode")
        check((base<=cr3<base+65536 and cr3%4096==0) if beta else cr3==0,"page table")
        check(image==obs["images"][beta] and retired==sha256(bytes(131072)).hexdigest(),
              "memory sample")
        last = end


def checksum(data):
    if len(data)%2:
        data += b"\x00"
    return sum(struct.unpack(f">{len(data)//2}H",data))%65535 == 0


def checked_packet(hexdata, direction, port):
    """Validate the common point-to-point test link before parsing TCP."""
    packet = bytes.fromhex(hexdata)
    check(40<=len(packet)<=576 and packet[0]==0x45 and packet[9]==6 and
          int.from_bytes(packet[2:4],"big")==len(packet) and
          not int.from_bytes(packet[6:8],"big")&0x3fff and
          20<=4*(packet[32]>>4)<=len(packet)-20, "packet shape")
    client,server = (0xc0000202,port),(0xc0000201,9070)
    src,dst,sp,dp = struct.unpack_from(">IIHH",packet,12)
    check(((src,sp),(dst,dp))==((client,server) if direction=="c" else (server,client)),
          "wire endpoint")
    pseudo = packet[12:20]+struct.pack(">HH",6,len(packet)-20)
    check(checksum(packet[:20]) and checksum(pseudo+packet[20:]), "packet checksum")
    return parts(packet)


def wire(obs,port,requests,reports):
    streams = {"c":("hello "+requests[0]+"\n"+"".join(requests[1:])).encode(),
               "s":("\n".join(reports)+"\n").encode()}
    bases = {}
    delivered = {"c":0, "s":0}
    acked = delivered.copy()
    offered = delivered.copy()
    seen = {"c":Counter(), "s":Counter()}
    drop = {k:set(v) if obs["losses"] else set() for k,v in LOSSES.items()}
    previous = 0
    hold = latest = 0
    for i,(us,direction,action,hexdata) in enumerate(obs["packets"]):
        check(previous<=us<=obs["duration_us"] and direction in streams, "packet event")
        previous = us
        flags,seq,ack,payload = checked_packet(hexdata,direction,port)
        other = "c" if direction=="s" else "s"
        if i<2:
            check((direction,flags)==(("c",2),("s",18))[i] and not payload and action=="pass",
                  "handshake")
            check(ack==(bases["c"] if i else 0),"handshake ack")
            bases[direction] = (seq+1)&MASK
            continue
        check(flags in (16,24), "reconnect, disconnect or bad flags")
        start = (seq-bases[direction])&MASK
        finish = start+len(payload)
        confirms = (ack-bases[other])&MASK
        # A pure ACK can refer to snd.nxt after an earlier payload was
        # dropped. Only an actual data segment advances the byte stream.
        ceiling = delivered[direction] if payload else offered[direction]
        check(start<=ceiling and finish<=len(streams[direction]),"sequence gap")
        check(acked[other]<=confirms<=delivered[other],"acknowledged unseen bytes")
        check(action in ("pass","drop","hold"),"link action")
        # The serial relay releases the return path only after its
        # synchronous inspection of the successor. A frame observed
        # before the sample must have been held or intentionally lost.
        if action=="pass" and direction=="c" and obs["gated"] and 0<latest<ROUNDS:
            check(us>=obs["samples"][latest][-1],"premature release")
        if action=="hold":
            check(direction=="c" and obs["gated"] and 0<latest<ROUNDS
                  and us<=obs["samples"][latest][0], "unexpected hold")
            hold += 1
        if payload:
            check(streams[direction][start:finish]==payload,"wire payload")
            if direction=="s":
                check(len(payload)==69 and start%69==0,"record size")
                n = start//69+1
                latest = max(latest,n)
                check(confirms==39+32*min(n,ROUNDS-1),"queued input absent")
                if obs["gated"]:
                    # The relay does not read more frames during a QMP
                    # sample. Every original report follows the current
                    # sample. A repeated report follows its successor's.
                    after = min(n+bool(seen["s"][n]),ROUNDS)
                    check(us>=obs["samples"][after-1][-1],"premature report")
            else:
                check((start==0 and finish==39) or
                      ((start-39)%32==0 and len(payload)==32),"input size")
                n = 1 if start==0 else 2+(start-39)//32
            if action=="drop":
                check(n in drop[direction] and seen[direction][n]==0, "unexpected loss")
                drop[direction].remove(n)
            seen[direction][n]+=1
            offered[direction] = max(offered[direction],finish)
        else:
            check(action!="drop","dropped non-data packet")
        if action!="drop":
            if payload:
                delivered[direction] = max(delivered[direction],finish)
            acked[other] = confirms
    check(len(bases)==2 and not any(drop.values()),"missing fault or handshake")
    for key in streams:
        check(acked[key]==delivered[key]==len(streams[key]),"unacknowledged stream")
        check(set(seen[key])==set(range(1,ROUNDS+1)), "record count")
        if obs["losses"]:
            check(all(seen[key][g]>1 for g in LOSSES[key]),"missing retransmission")
    return bases,seen,hold


def verify(host,client,obs):
    port,requests,reports,times = peer(client)
    samples(obs)
    bases,seen,hold = wire(obs,port,requests,reports)
    states = portable_states([0]+[40]*100+[3])
    chain,acc = bytes(32),0x811c9dc5
    check("fail " not in host,"host failure")
    # The integrated harness verifies additional native and fault records.
    # Discount one failed jump per explicit candidate rejection and retry.
    lines = []
    for line in host.splitlines():
        if line.startswith("rollback "):
            check(lines and lines[-1].startswith("jump "),"rollback order")
            lines.pop()
        if line.startswith(("kernel ","host-ready","retired ","init ","tasks ","ccm ",
                            "sent ","queues ","jump ","host-complete")):
            lines.append(line)
    expected = []
    retries = 0
    for g in range(1,ROUNDS+1):
        role = (g-1)%2
        image,root = obs["images"][role],obs["roots"][role]
        name = ("alpha","beta")[role]
        base = (2+2*role)<<20
        other = (6<<20)-base
        order = ("01","10")[role]
        data = requests[g-1].encode()
        for byte in data:
            acc = (acc^byte)*16777619&MASK
        chain = sha256(b"THOST002"+struct.pack(">I",g)+chain+bytes.fromhex(image)+states[g]+
                       data+struct.pack(">I",acc)+bytes.fromhex(root)).digest()
        check(reports[g-1]==f"{g:03d}{name[0]}{chain.hex()}","report digest")
        out,queued = (69,32) if g<ROUNDS else (0,0)
        seq = (bases["s"]+69*(g-1))&MASK
        rcv = (bases["c"]+39+32*min(g,ROUNDS-1))&MASK
        if g==ROUNDS:
            retries += seen["s"][g]-1
        expected.extend([f"kernel {name} base {base} sha256 {image}",
                         "host-ready" if g==1 else f"retired {other} bytes 131072",
                         f"init {name} order {order} root {root}",
                         f"tasks ring3 step {min(g*40,4003)} stream {acc} port {port}",
                         "ccm "+states[g].hex(), f"sent {g} {name} {chain.hex()}",
                         f"queues {seq} {out} {rcv} {queued} {retries}",
                         "host-complete" if g==ROUNDS else f"jump {other}"])
        if g<ROUNDS:
            retries += seen["s"][g]-1
    check(lines==expected, "host transcript, execution states or queues")
    gaps = sorted(b-a for a,b in zip(times,times[1:]))
    return (f"verified 100 handoffs, 101 reports, port {port}, 4003 steps, "
            f"repeats server={retries} client={sum(seen['c'].values())-ROUNDS}, "
            f"held={hold}, Linux inter-report gaps (us) median={(gaps[49]+gaps[50])/2:g} "
            f"p99={gaps[98]} max={gaps[99]}")


def replay(path):
    path = Path(path)
    return verify((path/"host.log").read_text(),(path/"peer.log").read_text(),
                  json.loads((path/"observer.json").read_text()))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths",type=Path,nargs="+")
    for path in parser.parse_args().paths:
        print(path,replay(path))
