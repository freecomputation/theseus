"""A trusted external reference, transaction log and output device."""
import sqlite3
from functools import reduce
from operator import xor
from struct import pack
from hashlib import sha256


def frame(g,c,s):
    if not 1<=g<=100:
        return 0
    i=sum(min(k+1,8) for k in range(2-g%2,g,2))+(c-g)%8
    data=s|(i<<32)|((g&1)<<41)
    w=0
    for k in range(1,49):
        if k&(k-1):
            w|=(data&1)<<(k-1)
            data>>=1
    for j in (1,2,4,8,16,32):
        w|=(sum(w>>(k-1)&1 for k in range(1,49) if k&j)%2)<<(j-1)
    return (w&((1<<47)-1))|((w.bit_count()%2)<<47)|((g&1)<<48)


def report(g,c,s):
    if not g:
        return 'T'+' 00000000'*12
    n=min(g*10,1000)
    h=int(g==101)
    series=[k*(2001-k)//2 for k in range(1,n+1)]
    w=frame(g,c,s)
    values=[g,min(g*40,4003),4+2*h,h,1001-n-h,1,series[-1],
            reduce(xor,series),s,c,w>>32,w&0xffffffff]
    return 'T'+''.join(' %08x'%x for x in values)


def rol(x,k):
    k%=32
    return ((x<<k)|(x>>(32-k)))&0xffffffff


class Log:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,reply TEXT);
        CREATE TABLE IF NOT EXISTS output(lba INTEGER PRIMARY KEY, content BLOB);
        CREATE TABLE IF NOT EXISTS lease(epoch INTEGER);
        INSERT INTO lease SELECT 0 WHERE NOT EXISTS(SELECT 1 FROM lease);
        """)
        self.reload()

    def reload(self):
        row=self.db.execute('select reply from events order by id desc limit 1').fetchone()
        self.g,self.c,self.s=0,0,0
        if row:
            a=row[0].split()
            self.g,self.c,self.s=[int(a[i],16) for i in (1,10,9)]

    def claim(self,expected=None,checkpoint=None):
        with self.db:
            self.db.execute('begin immediate')
            current=self.db.execute('select epoch from lease').fetchone()[0]
            # Experiment 43 reserves negative epochs for sealed journals.
            if current<0 or (expected is not None and current!=expected):
                return None
            # A standby may have opened before the last owner's final commit.
            self.reload()
            self.db.execute('update lease set epoch=epoch+1')
            if checkpoint:
                checkpoint('grant')
            epoch=self.db.execute('select epoch from lease').fetchone()[0]
        if checkpoint:
            checkpoint('granted')
        return epoch

    def accept(self,epoch,num,x,cmd,line,checkpoint=None):
        # Inputs come from the trusted client. Never take an epoch,
        # sequence or command from the guest as authorization.
        with self.db:
            self.db.execute('begin immediate')
            if epoch<=0 or epoch!=self.db.execute('select epoch from lease').fetchone()[0]:
                return 'fenced'
            if num!=self.g+1 or self.g>=101 or cmd not in (0,1):
                return 'sequence'
            s=rol(self.s,5)^((x+self.g)&0xffffffff)
            c=(self.c+1+cmd)%8
            if line!=report(num,c,s):
                return 'invalid'
            self.db.execute('insert into events values(?,?)',(num,line))
            if checkpoint:
                checkpoint('event')
            total=int(line.split()[7],16)
            for j in range(cmd+1):
                sector=(self.c+j)%8
                seed=(num*0x01010101 ^ total ^ s ^ x ^ sector*0x9e3779b9)&0xffffffff
                buf=pack('<128I',*(rol(seed,k)^k for k in range(128)))
                self.db.execute('replace into output values(?,?)',(sector,buf))
                if checkpoint:
                    checkpoint('sector'+str(j+1))
        if checkpoint:
            checkpoint('durable')
        self.g,self.c,self.s=num,c,s
        return 'commit'

    def image(self):
        disk=bytearray([0xa5])*(1<<20)
        for sector,buf in self.db.execute('select * from output'):
            off=(8+sector)*512
            disk[off:off+512]=buf
        return sha256(disk).hexdigest()
