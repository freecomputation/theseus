/* A narrow, single-threaded profile for the pinned amd64 cksum. */
static long stepped_read(int,void *,unsigned long);
#include "../stock/abi.c"

enum { BLOCK=16384 };
static const uintptr_t targets[]={0x602a9f,0x602ac6,0x602b13,0x602b9f,0x602ba8};
struct cpu {
    uint64_t pc, flags, r[15], steps;
};
_Static_assert(sizeof(struct saved)==104, "state");
_Static_assert(sizeof(struct cpu)==144, "cpu");
#define CPU ((struct cpu *)(arena.bytes+104))
extern void arm_trace(void);
extern void set_handler(void);
extern _Noreturn void restore_cpu(void);
extern const unsigned char order[18];

static long stepped_read(int fd,void *buf,unsigned long len) {
    if(fd || len!=BLOCK || S.generation>5) quit(96);
    if(S.consumed==2*BLOCK*(S.generation+1)) {
        if(!last) quit(97); /* no cooperative fallback */
        return 0;
    }
    size_t done=0;
    while(done<BLOCK) {
        long n=read_fd(0,(char *)buf+done,BLOCK-done);
        if(n<=0) quit(98);
        done+=n;
    }
    S.consumed+=BLOCK;
    if(!last && S.consumed==2*BLOCK*(S.generation+1)) {
        CPU->steps=0;
        arm_trace();
    }
    return BLOCK;
}

/* Both kernels supply a machine context with a different register order. */
void stepped(const uint64_t *g,const void *fp) {
    if(++CPU->steps>256 || S.generation>=5) quit(99);
    if(g[order[0]]!=targets[S.generation]) return;
    CPU->pc=g[order[0]];
    CPU->flags=g[order[1]] & 0x8d5; /* arithmetic flags only */
    S.sp=g[order[2]];
    for(int i=0;i<15;i++) CPU->r[i]=g[order[3+i]];
    if(!fp) quit(100);
    memcpy(arena.bytes+256,fp,512);
    publish();
}
int trap_prepare(unsigned long flags) {
    int resume=stock_prepare(flags);
    if(!last) set_handler();
    if(!resume) return 0;
    if(!S.generation || S.generation>5 ||
       CPU->pc!=targets[S.generation-1] ||
       S.consumed!=2*BLOCK*S.generation || CPU->flags & ~0x8d5UL ||
       CPU->steps==0 || CPU->steps>256) quit(101);
    restore_cpu();
}
