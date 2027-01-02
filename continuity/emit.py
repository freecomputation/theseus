"""Compile checked contracts into sender and receiver transition tables."""
import argparse
from pathlib import Path
import json
from check import verify,unique_fields
from compile44 import solve,prefixes
from chain import solve_chain

BAD=65535


def build(model,cert,blocks=None,next_blocks=None):
    """An explicit next layer changes the export alphabet. [] makes it final."""
    verify(model,cert)
    repeat=blocks is not None
    live=sorted(prefixes(model))
    if not repeat:
        blocks=[[s for s in live if cert['codes'][s]==k] for k in range(cert['count'])]
    if not blocks or any(not b or not set(b)<=set(live) for b in blocks):
        raise ValueError('invalid blocks')

    outgoing=blocks if repeat else []
    if next_blocks is not None:
        outgoing=next_blocks
    if any(not b or not set(b)<=set(live) for b in outgoing):
        raise ValueError('invalid outgoing blocks')

    def cover(cell,family):
        for i,b in enumerate(family):
            if cell.issubset(b):
                return i
        raise ValueError('no label covers '+str(sorted(cell)))

    cells=[]
    ids={}
    def index(r,states):
        pair=(r,tuple(sorted(set(states))))
        if pair not in ids:
            ids[pair]=len(cells)
            cells.append(pair)
        return ids[pair]

    for s in live:
        index(-1,[s])
    install=[]
    for r,rec in enumerate(model['receivers']):
        for k,block in enumerate(blocks):
            for z in sorted({rec['side'][s] for s in block}):
                group=[s for s in block if rec['side'][s]==z]
                install.append([r,z,k,index(r,group)])
    replies=[None]
    rows=[]
    # Intern images to closure. Each installed row tracks all possible true states.
    for r,states in cells:
        family=blocks if r<0 else outgoing
        row=[cover(set(states),family) if family else BAD]
        for a in range(len(model['commands'])):
            outcomes=[model['steps'][s][a] for s in states]
            target=index(r,[t for t,_ in outcomes])
            reply=None
            if r>=0:
                mask=model['receivers'][r]['mask']
                outputs={tuple(v[j] for j in mask) for _,v in outcomes}
                if len(outputs)!=1:
                    raise ValueError('ambiguous projected reply')
                reply=list(outputs.pop())
            if reply not in replies:
                replies.append(reply)
            row.extend([target,replies.index(reply)])
        rows.append(row)
    return dict(start=ids[-1,(model['start'],)],install=install,rows=rows,
                replies=replies,blocks=blocks,cells=cells)


def emit(profiles,out):
    # Header per profile: start, stride, row base, install base, install count.
    data=[0]*(5*len(profiles))
    for p,t in enumerate(profiles):
        base=len(data)
        for row in t['rows']:
            data.extend(row)
        pos=len(data)
        for item in t['install']:
            if any(not 0<=v<256 for v in item[:3]):
                raise ValueError('expected byte-valued receiver, context and label')
            data.extend(item)
        data[p*5:p*5+5]=[t['start'],len(t['rows'][0]),base,pos,len(t['install'])]
        if len(t['replies'])>=BAD or len(t['rows'][0])>513:
            raise ValueError('profile exceeds sample ABI')
    if len(data)>=BAD or len(profiles)>256:
        raise ValueError('tables exceed sample ABI')
    values=',\n'.join(','.join(map(str,data[i:i+16])) for i in range(0,len(data),16))
    out.mkdir(exist_ok=True,parents=True)
    (out/'tables.rs').write_text('const NUM: usize = %d;\nstatic DATA: [u16; %d] = [\n%s\n];\n'%
                                 (len(profiles),len(data),values))
    (out/'tables.h').write_text('#define NUM %d\nstatic const uint16_t data[] = {\n%s\n};\n'%
                                (len(profiles),values))
    (out/'replies.json').write_text(json.dumps([p['replies'] for p in profiles])+'\n')
    print('PACK',len(profiles),'profiles',len(data),'u16 entries')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('models',type=Path,nargs='+')
    args=cli.parse_args()
    profiles=[]
    for file in args.models:
        model=json.loads(file.read_text(),object_pairs_hook=unique_fields)
        cert=solve(model)
        chain=solve_chain(model,cert)
        profiles.extend([build(model,cert),build(model,cert,chain['blocks'])])
        print('COMPILE',file.stem,'once',cert['count'],cert['bits'],
              'chain',chain['count'],chain['bits'],'pairs',chain['pairs'])
    emit(profiles,args.out)
