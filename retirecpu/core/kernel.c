/* Disposable x86 PC. The BSP reserves this CPU and its private memory before
   launching Linux. No Linux stack, page table or interrupt vector is used. */
#include "platform.h"
#include "digest.h"
#include "wire.h"

#define CONSOLE 0xe9
#define PRIVATE_TASK (BASE+0x20000)
#define FRAME ((u8 *)(BASE+0x40000))
#define FRAME_SIZE (512u<<10)
#define READY (*(volatile u32 *)(BASE+0xf0000))
extern const u8 _binary_task_bin_start[], _binary_task_bin_end[];

static void text(const char *s) {
    while (*s) out(CONSOLE,*s++);
}
static void decimal(u32 v) {
    if (v>=10) decimal(v/10);
    out(CONSOLE,'0'+v%10);
}
static void record(const char *label,const u8 *bytes,unsigned length) {
    char line[273];
    hex(line,bytes,length);
    text(label); text(line); text("\n");
}
static void halt(void) __attribute__((noreturn));
static void halt(void) {
    for (;;) __asm__ volatile("cli; hlt");
}
static void fail(const char *why) __attribute__((noreturn));
static void fail(const char *why) {
    text("retirecpu-fail "); text(why); text("\n");
    halt();
}

static u32 big(const u8 *p) {
    return (u32)p[0]<<24 | (u32)p[1]<<16 | (u32)p[2]<<8 | p[3];
}
static void encode(u8 *p,u32 v) {
    p[0]=v>>24; p[1]=v>>16; p[2]=v>>8; p[3]=v;
}
static int zero(const u8 *p,u32 n) {
    while (n--) if (*p++) return 0;
    return 1;
}

/* Only access the shared PCI configuration address port before the BSP
   starts Linux. SeaBIOS has already assigned the ivshmem-plain BAR. */
static u32 pci(unsigned offset) {
    u32 value;
    __asm__ volatile("outl %0,%w1" :: "a"(0x80002000u+offset), "d"(0xcf8));
    __asm__ volatile("inl %w1,%0" : "=a"(value) : "d"(0xcfc));
    return value;
}
static uint64_t ticks(void) {
    u32 lo,hi;
    __asm__ volatile("rdtsc" : "=a"(lo), "=d"(hi) :: "memory");
    return (uint64_t)hi<<32 | lo;
}
#ifdef AUTONOMOUS
#include "../../autonomous/console.h"
#endif
#ifdef REJOIN
#include "../../rejoin/cpu.h"
#ifdef RECLAIM
#include "../../reclaim/ram.h"
#endif
#endif
static const u8 *receive(void) {
    if (pci(0)!=0x11101af4) fail("device");
    u32 bar=pci(0x18);
    if ((bar&7)!=4 || pci(0x1c) || (bar&0xffff0) || bar<0x20000000u)
        fail("bar");
    bar&=~15u;
    text("retirecpu-ready theseus "); decimal(bar); text("\n");
#ifdef AUTONOMOUS
    serial(CONSOLE_RX);
    READY=1;
    shutdown_record((const u8 *)bar);
#else
    READY=1;
    const volatile u32 *commit=(const volatile u32 *)bar;
    /* Two little endian words spelling TCPU0001. Ignore transient reads
       of all ones while the guest enumerates its PCI devices. */
    while (commit[0]!=0x55504354 || commit[1]!=0x31303030)
        __asm__ volatile("pause");
#ifdef REJOIN
    serial(GATE);
    grant("rejoin-wait 0\n",'A');
#else
    uint64_t start=ticks();
    while (ticks()-start<6000000000ull) __asm__ volatile("pause");
#endif
#endif
    text("retirecpu-adopt theseus\n");
    return (const u8 *)bar;
}

struct header {
    u8 magic[8], snapshot[136], program[28], native, frame_hash[32];
    u8 wire[55], previous[32], tcp, reserved[187], hash[32];
};
_Static_assert(sizeof(struct header)==512,"transfer header");

#ifdef AUTONOMOUS
#include "../../autonomous/check.h"
#ifdef SLOT_FAULT
#include "../../quorum/slots.h"
#endif
#endif

static u32 wire_crc(const u8 *p) {
    u32 crc=~0u;
    for (unsigned i=0;i<51;i++) {
        crc^=p[i];
        for (unsigned j=0;j<8;j++) crc=(crc>>1)^((crc&1)?0xedb88320u:0u);
    }
    return ~crc;
}
static void report(struct header *h) {
    u8 *w=h->wire;
    struct tcp c={.port=(w[8]<<8)|w[9], .snd=big(w+10),
                  .rcv=big(w+14), .completed=1};
    copy(c.challenge,w+19,32);
    u8 payload[208], hash[32];
    copy(payload,"BRIDGET1",8);
    copy(payload+8,h->previous,32);
    copy(payload+40,h->snapshot,136);
    copy(payload+176,c.challenge,32);
    digest(payload,sizeof(payload),hash);
    char line[65];
    hex(line,hash,32);
    serial(0x2f8);
    if (tcp_report(&c,2,"theseus",line)) fail("tcp");
    while (!(in(0x2fd)&64)) {}
    encode(w+10,c.snd); encode(w+14,c.rcv);
    w[18]=c.completed;
    copy(w+19,c.challenge,32);
    encode(w+51,wire_crc(w));
    record("retirecpu-wire theseus ",w,55);
}

static unsigned validate(const struct header *h) {
    u8 hash[32];
    digest((const u8 *)h+8,472,hash);
    if (!same(h->magic,"TCPU0001",8) || !same(hash,h->hash,32) ||
        h->native>1 || h->tcp>1 || !zero(h->reserved,sizeof(h->reserved)) ||
        (!h->native && !zero(h->frame_hash,32)) ||
        (!h->tcp && (!zero(h->wire,55) || !zero(h->previous,32))))
        fail("header");
    if (h->tcp && (!same(h->wire,"WIRETCP1",8) || h->wire[18]!=1 ||
        wire_crc(h->wire)!=big(h->wire+51))) fail("wire");
    const u8 *s=h->snapshot;
    digest(s,104,hash);
    if (!same(s,"TCCM0001",8) || !same(hash,s+104,32) || big(s+56) ||
        big(s+60)!=777 || big(s+64)!=5 || big(s+68)) fail("input");
    const u8 *p=h->program;
    unsigned n=(p[2]<<8)|p[3];
    static const u8 loop[]={1,1,0,1, 2,2,0,0, 4,3,2,0, 3,0,1,0, 5,0,0,2, 7,0,0,0};
    digest(p,28,hash);
    if (!same(s+8,hash,32) || p[0]!=1 || p[1] || !same(p+4,loop,24) ||
        n<388) fail("program");
    for (int i=0;i<4;i++) if (big(s+72+8*i)) fail("register");
    if (big(s+76)!=n-194 || big(s+84)!=1) fail("counter");
    return n;
}

/* The original interpreter keeps its pc and step in ESI and EDI. Ring 3
   cannot address either the incoming BAR or this CPU's kernel memory. */
static u32 execute(struct header *h,unsigned n) {
    u8 *s=h->snapshot;
    u32 task=PRIVATE_TASK;
#ifdef RECLAIM
    /* CPU 0 must stay in reserved memory while Linux still owns RAM. */
    if (processor()==1) task=NEW_TASK;
#endif
    u32 *r=(void *)(task+4096);
    clear((void *)task,20480);
    copy((void *)task,_binary_task_bin_start,
         (u32)_binary_task_bin_end-(u32)_binary_task_bin_start);
    for (int i=0;i<4;i++) r[i]=big(s+76+8*i);
    copy((u8 *)r+64,h->program,28);
    struct cpu user={.edi=big(s+60), .esi=big(s+64), .cs=27, .flags=2,
                     .sp=16384, .ss=35};
    segment(3,task,4095,0x40fa00);
    segment(4,task+4096,16383,0x40f200);
    u32 total=4*n+3;
    while (user.edi<total) {
        u32 next=user.edi+777;
        if (next>total) next=total;
        launch(&user);
        if (user.cs!=27 || user.ss!=35 || user.sp!=16384 || user.pc>=4096 ||
            user.edi!=next || r[4]!=(next==total)) fail("task");
        if (next==1554 || next==total) {
            encode(s+60,user.edi); encode(s+64,user.esi); encode(s+68,r[4]);
            for (unsigned i=0;i<4;i++) encode(s+76+8*i,r[i]);
            digest(s,104,s+104);
            record("retirecpu-state theseus ",s,136);
#ifdef REJOIN
            if (next==1554) {
#ifdef AUTONOMOUS
                publish(h);
#ifdef SLOT_FAULT
                replicate();
#endif
#else
                copy(BACK,h,sizeof(*h));
                digest((const u8 *)BACK+8,472,BACK->hash);
#endif
                restart_ap();
            }
            copy(FINAL,s,136);
#endif
        }
    }
    if (user.esi!=6 || r[0] || r[1]!=1 || r[2]!=n*(n+1)/2) fail("sum");
    return r[2];
}

#ifdef RESUME
#include "native.h"
#endif

void kernel(void) {
#ifdef START_MODE
    if (processor()==1) enter_ap();
#endif
    clear(gdt,sizeof(gdt)); clear(idt,sizeof(idt)); clear(tss,sizeof(tss));
    install();
    struct header h;
    unsigned n;
#ifdef REJOIN
    if (processor()==1) {
        u8 hash[32];
#ifdef SLOT_FAULT
        recover();
#endif
        copy(&h,BACK,sizeof(h));
        digest((const u8 *)&h+8,472,hash);
        if (!same(h.magic,"TCPU0001",8) || !same(hash,h.hash,32) ||
            big(h.snapshot+60)!=1554 || big(h.snapshot+64)!=2) fail("reschedule");
        n=(h.program[2]<<8)|h.program[3];
#ifdef AUTONOMOUS
        checkpoint(&h,1554);
        text("autonomous-active 1\n");
        observe_for(600000000ull);
#ifdef RECLAIM
        reclaim_ram();
#endif
#else
        grant("rejoin-active 1\n",'C');
#endif
        goto resumed;
    }
#endif
    const u8 *bar=receive();
    copy(&h,bar,sizeof(h));
    n=validate(&h);
#ifdef AUTONOMOUS
    checkpoint(&h,777);
#endif
    if (h.native) {
        u8 hash[32];
        copy(FRAME,bar+4096,FRAME_SIZE);
        digest(FRAME,FRAME_SIZE,hash);
        if (!same(hash,h.frame_hash,32)) fail("frame");
        record("retirecpu-cksum theseus carried=",hash,32);
    }
#ifdef REJOIN
resumed:
    ;
#endif
    u32 sum=execute(&h,n);
    if (h.tcp) report(&h);
#ifdef RESUME
    if (!h.native) fail("missing frame");
    resume_cksum();
#endif
#ifdef REJOIN
#ifdef START_MODE
    if (OWNER!=(processor() ? AP : BSP)) fail("wrong owner");
    text("autonomous-finished "); decimal(processor()); text("\n");
#else
    if (processor()!=1) fail("wrong finisher");
#ifdef AUTONOMOUS
    text("autonomous-finished 1\n");
#else
    text("rejoin-finished 1\n");
#endif
#endif
#endif
    text("retirecpu-pass steps="); decimal(4*n+3);
    text(" sum="); decimal(sum); text("\n");
    halt();
}
