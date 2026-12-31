/* Freestanding cooperative i386 host. No firmware calls after entry. */
#include "platform.h"
#include "wire.h"
#include "digest.h"
#ifdef FLIGHT
#include "../flight/flight.h"
#define ROUNDS FLIGHT_ROUNDS
#define QUANTUM 40u
#elif defined(STANDALONE)
#define ROUNDS 101
#define QUANTUM 40u
#else
#define ROUNDS 6
#define QUANTUM 777u
#endif

#define ROLE (BASE == 0x200000 ? 0 : 1)
#if ROLE
#define NAME "beta"
#else
#define NAME "alpha"
#endif
#define TARGET (0x600000-BASE)
#define IMAGE 65536
#define INIT (BASE+IMAGE)
#define TASK(i) (0x800000u+(i)*0x10000u)
#define DATA(i) ((u8 *)(TASK(i)+4096))
#define EXPECT(i) ((u8 *)(0x150000u+32*(i)))

#ifdef NATIVE
#include "../native/native.h"
#endif
struct handoff {
    u32 completed;
    struct cpu user[2];
    struct tcp conn;
    u8 report[32],memory[2][32];
#ifdef FLIGHT
    struct flight pending;
#endif
#ifdef NATIVE
    struct native app;
#endif
    u8 seal[32];
};
#if defined(EXPERIMENT) && defined(NATIVE) && defined(FLIGHT)
_Static_assert(__builtin_offsetof(struct handoff,app)==368,"native observer offset");
_Static_assert(sizeof(struct handoff)==460,"native observer size");
#endif
#ifdef EXPERIMENT
static struct handoff *const h=(void *)(BASE+0x15000);
#else
static struct handoff *const h=(void *)0x600000;
#endif
static const u8 program[]={
    1,0,3,232, 1,1,0,1, 2,2,0,0, 4,3,2,0, 3,0,1,0, 5,0,0,2, 7,0,0,0
};
static void big(u8 *p,u32 n) {
    p[0]=n>>24; p[1]=n>>16; p[2]=n>>8; p[3]=n;
}
static void snapshot(u8 *b) {
    const u32 *r=(const u32 *)DATA(0);
    clear(b,136);
    copy(b,"TCCM0001",8);
    digest(program,sizeof(program),b+8);
    for(unsigned i=0;i<16;i++) b[40+i]=i*17;
    big(b+60,h->user[0].edi);
    big(b+64,h->user[0].esi);
    big(b+68,r[4]);
    for(unsigned i=0;i<4;i++) big(b+76+8*i,r[i]);
    digest(b,104,b+104);
}
static void init_users(void) {
    for (unsigned i=0;i<2;i++) {
        clear((void *)TASK(i),20480);
        copy((void *)TASK(i),(void *)(0x130000u+i*65536u),4096);
        h->user[i]=(struct cpu){.cs=27,.ss=35,.flags=2,.sp=16384};
    }
    copy(DATA(0)+64,program,sizeof(program));
}
static void seal(int check) {
    u8 v[32];
    for (unsigned i=0;i<2;i++) {
        digest((void *)TASK(i),20480,v);
        if (check && !same(h->memory[i],v,32)) stop("fail task image");
        copy(h->memory[i],v,32);
    }
    digest(h,(u32)h->seal-(u32)h,v);
    if (check && !same(h->seal,v,32)) stop("fail handoff seal");
    copy(h->seal,v,32);
}
static void verify_image(u32 address,unsigned role) {
    u8 v[32];
    digest((void *)address,IMAGE,v);
    if (!same(v,EXPECT(role),32)) stop("fail kernel image");
}

/* Beta runs with a private page directory. Identity mappings are
   supervisor-only. User instructions see the original physical pages
   through a different linear address, with read-only code. */
#if ROLE
static u32 directory[1024] __attribute__((aligned(4096)));
static u32 pages[4][1024] __attribute__((aligned(4096)));
static void paging(void) {
    for(unsigned i=0;i<3;i++) {
        directory[i]=(u32)pages[i]|3;
        for(unsigned j=0;j<1024;j++)
            pages[i][j]=(i<<22)|(j<<12)|3;
    }
    directory[4]=(u32)pages[3]|7;
    for(unsigned i=0;i<2;i++)
        for(unsigned j=0;j<5;j++)
            pages[3][i*16+j]=(TASK(i)+(j<<12))|(j?7:5);
#ifdef NATIVE
    for(unsigned j=0;j<256;j++)
        pages[3][256+j]=(0x900000u+(j<<12))|7;
#endif
    for(unsigned j=0;j<5;j++)
        pages[3][32+j]=(INIT+(j<<12))|(j?7:5);
    u32 cr0;
    __asm__ volatile("mov %0,%%cr3"::"r"(directory):"memory");
    __asm__ volatile("mov %%cr0,%0":"=r"(cr0));
    __asm__ volatile("mov %0,%%cr0"::"r"(cr0|0x80010000u):"memory");
}
#endif
#define LINEAR(i) (TASK(i)+(ROLE?0x800000u:0))

/* Each installed image supplies its own read-only root and user-mode
   init. Init chooses which runnable task to dispatch. Its pages belong
   to the runtime slot and are destroyed with the old kernel. */
struct file { char name[24]; u32 offset, size; };
extern const struct { char magic[8]; struct file files[2]; u8 rest[4024]; } rootfs;
_Static_assert(sizeof(rootfs)==4096,"root page");
static const u8 *lookup(const char *name, unsigned length, unsigned *size) {
    for(unsigned i=0;i<2;i++) {
        const struct file *f=&rootfs.files[i];
        if(!same(f->name,name,length)) continue;
        if(f->offset<72 || f->offset>=sizeof(rootfs) || !f->size ||
           f->size>sizeof(rootfs)-f->offset) stop("fail file bounds");
        *size=f->size;
        return (const u8 *)&rootfs+f->offset;
    }
    stop("fail missing file");
}
static void run_init(u8 *root_digest) {
    unsigned n;
    static const char release[]="ID=" NAME "\n";
    if(!same(rootfs.magic,"TROOT001",8)) stop("fail root");
    const u8 *id=lookup("etc/os-release",sizeof("etc/os-release"),&n);
    if(n!=sizeof(release)-1 || !same(id,release,n)) stop("fail release");
    const u8 *code=lookup("sbin/init",sizeof("sbin/init"),&n);
    clear((void *)INIT,20480);
    copy((void *)INIT,code,n);
    struct cpu init={.cs=27,.ss=35,.flags=2,.sp=16384};
    unsigned done=0;
    char order[3]={0},text[65];
    for(unsigned i=0;i<3;i++) {
        init.eax=done;
        dispatch(&init,ROLE?LINEAR(2):INIT);
        unsigned request=init.eax;
        if(i==2) {
            if(request || done!=3) stop("fail init completion");
            break;
        }
        if((request!=1 && request!=2) || (done&request)) stop("fail init dispatch");
        unsigned task=request-1;
        order[i]='0'+task;
        dispatch(&h->user[task],LINEAR(task));
        done|=request;
    }
    digest(&rootfs,sizeof(rootfs),root_digest);
    hex(text,root_digest,32);
    print("init " NAME " order "); print(order); print(" root "); print(text); print("\n");
}

#ifdef EXPERIMENT
#include "../capstone/transfer.h"
#ifdef NATIVE
#include "../capstone/schedule.h"
#endif
void kernel(u32 incoming) {
#else
void kernel(void) {
#endif
    char line[273];
    /* BSS starts zero. Check incoming bytes before installing any tables. */
#ifdef STANDALONE
    if(!incoming) console_init();
#else
    serial(0x3f8);
#endif
    verify_image(BASE,ROLE);
    install();
#if ROLE
    paging();
#endif
#ifdef EXPERIMENT
    if(incoming) {
        adopt();
    } else {
        clear(h,sizeof(*h));
        clear((void *)0x100000,IMAGE);
        clear((void *)TARGET,2*IMAGE);
        print("loader retired\n");
    }
#endif
    u32 g=h->completed;
    if (g>=ROUNDS || g%2!=ROLE || h->conn.completed!=g) stop("fail generation");
    hex(line,EXPECT(ROLE),32);
    print("kernel " NAME " base "); number(BASE); print(" sha256 "); print(line); print("\n");
    if (!g) {
#ifndef STANDALONE
        serial(0x2f8);
#endif
        init_users();
        print("host-ready\n");
#ifndef STANDALONE
        if (tcp_accept(&h->conn)) stop("fail connect");
#endif
    } else {
        seal(1);
#if defined(NATIVE) && defined(EXPERIMENT) && defined(FLIGHT)
        /* Keep a read-only copy of the accepted state for the observer.
           The live endpoint may start consuming the queue immediately. */
        copy((void *)(BASE+0x19800),h,sizeof(*h));
#endif
        /* Erase the retired image, stack and old descriptors. The inert
           installation copies and the two task regions are separate. */
        clear((void *)TARGET,2*IMAGE);
        for(u32 i=0;i<2*IMAGE;i++)
            if (((volatile u8 *)TARGET)[i]) stop("fail retirement");
        print("retired "); number(TARGET); print(" bytes 131072\n");
    }
#ifdef FLIGHT
    if (flight_resume(&h->conn,&h->pending,g)) stop("fail flight resume");
#endif
#ifdef STANDALONE
    progress(g,NAME);
    hex(line,h->report,16);
    copy(h->conn.challenge,line,33);
#endif
    copy(DATA(1),h->conn.challenge,32);
    u8 root_digest[32];
    run_init(root_digest);
#ifdef NATIVE
    run_native(g);
#endif
    g++;
    if (h->user[1].edi!=g || h->user[1].sp!=16380 ||
        h->user[0].edi!=(g==ROUNDS ? 4003u : QUANTUM*g)) stop("fail task progress");
    u32 accumulator=*(u32 *)(DATA(1)+16380);
    print("tasks ring3 step "); number(h->user[0].edi);
    print(" stream "); number(accumulator); print(" port "); number(h->conn.port); print("\n");

    /* Bind native execution and the live TCP input into one peer report. */
    u8 b[280];
    copy(b,"THOST002",8);
    big(b+8,g);
    copy(b+12,h->report,32);
    copy(b+44,EXPECT(ROLE),32);
    snapshot(b+76);
    copy(b+212,h->conn.challenge,32);
    big(b+244,accumulator);
    copy(b+248,root_digest,32);
    digest(b,sizeof(b),h->report);
    hex(line,b+76,136);
    print("ccm "); print(line); print("\n");
    hex(line,h->report,32);
#ifdef STANDALONE
    h->conn.completed=g;
#else
#ifdef FLIGHT
    if(flight_report(&h->conn,&h->pending,g,NAME,line)) stop("fail flight report");
#else
    if(tcp_report(&h->conn,g,NAME,line)) stop("fail report");
#endif
    while (!(in(0x2fd)&64)) {}
#endif
    h->completed=g;
#ifdef FLIGHT
    print("sent "); number(g); print(" " NAME " "); print(line); print("\n");
    print("queues "); number(h->pending.seq); print(" "); number(h->pending.out);
    print(" "); number(h->conn.rcv); print(" "); number(h->pending.in);
    print(" "); number(h->pending.retries); print("\n");
#else
#ifdef STANDALONE
    print("local ");
#else
    print("ack ");
#endif
    number(g); print(" " NAME " "); print(line); print("\n");
#endif
    if(g==ROUNDS) stop("host-complete");
    /* Observation interval only. This is outside the timed handoff. */
    for (int i=0;i<HOLD;i++) {timer(); while (!(in(0x61)&32)) {}}
    seal(0);
#ifdef EXPERIMENT
    transfer();
#else
    copy((void *)TARGET,(const void *)(0x110000+(1-ROLE)*IMAGE),IMAGE);
    verify_image(TARGET,1-ROLE);
    print("jump "); number(TARGET); print("\n");
    __asm__ volatile("jmp *%0"::"r"(TARGET):"memory");
    __builtin_unreachable();
#endif
}
