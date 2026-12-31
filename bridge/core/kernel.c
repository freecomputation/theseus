#include "platform.h"
#include "digest.h"
#define TASK 0x6100000
#define RECORD ((u8 *)0x6200000)
extern const u8 task[],task_end[];
static u32 big(const u8 *p) {
    return (u32)p[0]<<24 | (u32)p[1]<<16 | (u32)p[2]<<8 | p[3];
}
static void encode(u8 *p,u32 v){
    p[0]=v>>24; p[1]=v>>16; p[2]=v>>8; p[3]=v;
}
#ifdef BRIDGE
#include "tcp.h"
#endif
/* One sector per command, on the disposable QEMU IDE primary master. */
static void wait_ata(int data) {
    for (unsigned i=0;i<5000000;i++) {
        u8 status=in(0x1f7);
        if(status&128) continue;
        if(status&33) stop("bridge-fail disk");
        if(!data || (status&8)) return;
    }
    stop("bridge-fail timeout");
}
static void sector(u8 *buf,int write,unsigned lba){
    out(0x1f6,0xe0);
    for(int i=0;i<4;i++) (void)in(0x3f6);
    wait_ata(0);
    out(0x1f2,1); out(0x1f3,lba&255); out(0x1f4,lba>>8); out(0x1f5,0);
    out(0x1f7,write ? 0x30 : 0x20);
    wait_ata(1);
    for(int i=0;i<512;i+=2){
        uint16_t v;
        if(write) {
            v=buf[i]|(buf[i+1]<<8);
            __asm__ volatile("outw %0,%w1"::"a"(v),"d"(0x1f0));
        } else {
            __asm__ volatile("inw %w1,%0":"=a"(v):"d"(0x1f0));
            buf[i]=v; buf[i+1]=v>>8;
        }
    }
    wait_ata(0);
    if(write && !lba){ out(0x1f7,0xe7); wait_ata(0); }
}
/* NetBSD x86 bootinfo records, in physical memory. QEMU pc, 512 MiB.
   Keep the top 4 MiB reserved for firmware and ACPI tables. */
struct memory { uint64_t addr, length; u32 kind; } __attribute__((packed));
static const struct { u32 size,type; char name[16]; } root={24,1,"sd0a"};
static const struct { u32 size,type; char name[16]; u32 addr,speed; }
    console={32,6,"com",0x3f8,115200};
static const struct { u32 size,type,count; struct memory regions[4]; }
    map={92,9,4,{{0,639*1024,1},{639*1024,1024*385,2},{1<<20,507<<20,1},{508<<20,4<<20,2}}};
static const u32 info[]={3,(u32)&root,(u32)&console,(u32)&map};
typedef void (*start)(u32,u32,const u32 *,u32,u32,u32);
void kernel(void){
    serial(0x3f8);
    print("bridge-release theseus i386\n");
    install();
    u8 *s=RECORD,*program=s+136;
    u8 hash[32];
    digest(s,104,hash);
    if(!same(hash,s+104,32) || !same(s,"TCCM0001",8) || big(s+60)!=777) stop("bridge-fail input");
    digest(program,28,hash);
    if(!same(hash,s+8,32)) stop("bridge-fail program");
    clear((void *)TASK,20480);
    copy((void *)TASK,task,(u32)task_end-(u32)task);
    u32 *data=(void *)(TASK+4096);
    for(int i=0;i<4;i++) data[i]=big(s+76+8*i);
    copy((u8 *)data+64,program,28);
    struct cpu user={.edi=big(s+60),.esi=big(s+64),.cs=27,.flags=2,.sp=16384,.ss=35};
    dispatch(&user,TASK);
    if(user.edi!=1554) stop("bridge-fail task");
    print("bridge-task ring3 steps="); number(user.edi); print("\n");
    encode(s+60,user.edi); encode(s+64,user.esi);
    for(int i=0;i<4;i++) encode(s+76+8*i,data[i]);
    digest(s,104,s+104);
    char line[273];
    hex(line,s,136);
    print("bridge-state theseus "); print(line); print("\n");
    u8 raw[512];
    sector(raw,0,0);
    if(!same(raw,"BRIDGE00",8)||!same(raw+8,s+40,16)) stop("bridge-fail fixture");
    clear(raw,512);
    copy(raw,"BRIDGE01",8); copy(raw+8,s,197);
    if(s[164]) {
        u8 *frame=(void *)(100<<20);
        digest(frame,512<<10,hash);
        if(s[164]!=1 || !same(hash,s+165,32)) stop("bridge-fail frame digest");
        for(unsigned i=0;i<1024;i++) sector(frame+i*512,1,1+i);
        hex(line,hash,32);
        print("bridge-cksum theseus carried="); print(line); print("\n");
    }
#ifdef BRIDGE
    report(s,raw+205);
#endif
    sector(raw,1,0);
    print("bridge-theseus netbsd\n");
    ((start)0x20e000)(0,0,info,0,507*1024,639);
    stop("bridge-fail returned");
}
