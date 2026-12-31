/* i386 protected mode. COM1 is the console and COM2 is a private SLIP link. */
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
static inline u8 in(u16 port) {
    u8 v;
    __asm__ volatile("inb %1,%0":"=a"(v):"Nd"(port));
    return v;
}
static inline void out(u16 port,u8 v) {
    __asm__ volatile("outb %0,%1"::"a"(v),"Nd"(port));
}
#ifndef STANDALONE
static void serial(u16 p) {
    out(p+1,0); out(p+3,0x80); out(p,1); out(p+1,0);
    out(p+3,3); out(p+2,7); out(p+4,3);
}
static void put(u16 p,u8 v) {
    while (!(in(p+5)&32)) {}
    out(p,v);
}
void uart_write(u8 c) { put(0x2f8,c); }
#else
#include "../bare/console.h"
#endif
/* 1193182 Hz PIT channel 2. Leave the RTC and channel 0 alone. */
static void timer(void) {
    out(0x61,in(0x61)&~3);
    out(0x43,0xb0);
    out(0x42,59659&255); out(0x42,59659>>8);
    out(0x61,in(0x61)|1);
}
int uart_read(void) {
    for (int i=0;i<2;i++) {
        timer();
        do {
            if (in(0x2fd)&1) return in(0x2f8);
        } while (!(in(0x61)&32));
    }
    return -1;
}
static void print(const char *s) { while (*s) put(0x3f8,*s++); }
static void number(u32 n) {
    if(n>=10) number(n/10);
    put(0x3f8,'0'+n%10);
}
static void hex(char *s,const u8 *b,unsigned n) {
    static const char t[]="0123456789abcdef";
    while(n--) { *s++=t[*b>>4]; *s++=t[*b++&15]; }
    *s=0;
}
static void stop(const char *why) __attribute__((noreturn));
static void stop(const char *why) {
#ifdef STANDALONE
    console_end(why);
#endif
    print(why); print("\n");
    for(;;) __asm__ volatile("cli; hlt");
}
static void clear(void *dst,u32 n) {
    volatile u8 *p=dst;
    while(n--) *p++=0;
}
static void copy(void *dst,const void *src,u32 n) {
    u8 *d=dst;
    const u8 *s=src;
    while(n--) *d++=*s++;
}
static int same(const void *left,const void *right,u32 n) {
    const u8 *a=left,*b=right;
    while(n--) if (*a++!=*b++) return 0;
    return 1;
}

struct cpu {
    u32 edi,esi,ebp,unused,ebx,edx,ecx,eax,pc,cs,flags,sp,ss;
};
static u32 gdt[6][2], idt[256][2], tss[26];
struct table {u16 limit;u32 address;} __attribute__((packed));
extern void tables(struct table *,struct table *);
extern void launch(struct cpu *);
extern void yield_gate(void);

static void segment(unsigned i,u32 base,u32 limit,u32 flags) {
    gdt[i][0]=(limit&65535)|(base<<16);
    gdt[i][1]=((base>>16)&255)|(base&0xff000000)|(limit&0xf0000)|flags;
}
static void install(void) {
    segment(1,0,0xfffff,0xc09a00);
    segment(2,0,0xfffff,0xc09200);
    tss[1]=BASE+0x18000;
    tss[2]=16;
    tss[25]=sizeof(tss)<<16;
    segment(5,(u32)tss,sizeof(tss)-1,0x8900);
    idt[128][0]=0x80000|((u32)yield_gate&65535);
    idt[128][1]=0xee00|((u32)yield_gate&0xffff0000);
    struct table gd={sizeof(gdt)-1,(u32)gdt}, id={sizeof(idt)-1,(u32)idt};
    tables(&gd,&id);
}
static void dispatch(struct cpu *p,u32 base) {
    segment(3,base,4095,0x40fa00);
    segment(4,base+4096,16383,0x40f200);
    if (p->cs!=27||p->ss!=35||p->sp>16384||p->pc>=4096)
        stop("fail user frame");
    launch(p);
    if (p->cs!=27||p->ss!=35) stop("fail user privilege");
}
