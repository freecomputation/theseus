"""Independent replay, without importing VM or witness code."""
from hashlib import sha256


def predicted(seq,observe=None):
    # Work from the inputs, without guest, witness or observer imports.
    g=c=s=total=history=0
    disk=bytearray(b'\xa5'*(1<<20))
    digest=sha256()
    ranks=[0,0]
    for word,cmd in seq:
        s=(((s<<5)&0xffffffff)|(s>>27))^((word+g)&0xffffffff)
        g+=1
        if g<=100:
            for n in range(10*(g-1),10*g):
                total+=1000-n
                history^=total
        for _ in range(1+cmd):
            data=(g*0x1010101^word^total^s^c*0x9e3779b9)&0xffffffff
            for j in range(128):
                a=512*(8+c)+4*j
                disk[a:a+4]=(data^j).to_bytes(4,'little')
                data=((data<<1)&0xffffffff)|(data>>31)
            c=(c+1)%8
        w=0
        if g<=100:
            p=g&1
            rank=((ranks[p]+(c-g)%8)<<32)|s
            ranks[p]+=min(8,g+1)
            check=p*48
            for j in range(1,48):
                if j&(j-1):
                    if rank&1:
                        w|=1<<(j-1)
                        check^=j
                    rank>>=1
            for j in range(6):
                w|=((check>>j)&1)<<((1<<j)-1)
            w|=p<<48
            w|=(w.bit_count()%2)<<47
        machine=[4003,6,1,0] if g==101 else [40*g,4,0,1001-10*g]
        row=[g,*machine,1,total,history,s,c,w>>32,w&0xffffffff]
        line=('T'+''.join(' %08x'%v for v in row) )
        digest.update((line+'\n').encode())
        if observe:
            observe(line,bytes(disk[4096:8192]))
    return digest.hexdigest(),sha256(disk).hexdigest()


