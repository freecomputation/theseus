/* Only the isolated TCG topology started by rejoin/boot.S is supported.
   COM3 carries one-byte grants, never program or checkpoint bytes. */
#define GATE 0x3e8
#define BACK ((struct header *)(BASE+0xf1000))
#define FINAL ((u8 *)(BASE+0xf2000))

static unsigned processor(void) {
    u32 a,b,c,d;
    __asm__ volatile("cpuid":"=a"(a),"=b"(b),"=c"(c),"=d"(d):"a"(1));
    if (!(c>>31) || ((b>>16)&255)!=2 || (b>>24)>1) fail("topology");
    return b>>24;
}

static void grant(const char *label, char command) {
    text(label);
    while (!(in(GATE+5)&1)) __asm__ volatile("pause");
    if (in(GATE)!=(u8)command) fail("grant");
}

/* Exactly one target, the parked application processor in our guest.
   Its second vector is reserved in the boot memory map. */
#ifdef START_MODE
#include "../fence/owner.h"
#else
static void restart_ap(void) __attribute__((noreturn));
#endif
static void restart_ap(void) {
    volatile u32 *hi=(volatile u32 *)0xfee00310;
    volatile u32 *lo=(volatile u32 *)0xfee00300;
    if (processor()!=0) fail("wrong issuer");
#ifdef AUTONOMOUS
    text("autonomous-staged 0\n");
    observe_for(600000000ull);
#else
    grant("rejoin-staged 0\n",'B');
#endif
    for (unsigned i=0;i<2;i++) {
        *hi=0x01000000;
        *lo=i ? 0x8500 : 0xc500;
        while (*lo&4096) __asm__ volatile("pause");
        for (int j=0;j<10000;j++) __asm__ volatile("pause");
    }
    *hi=0x01000000;
#ifdef START_MODE
    DENIED=0;
    __atomic_store_n(&OWNER,OPEN,__ATOMIC_SEQ_CST);
#if START_MODE != 1
    *lo=0x609;
#endif
    decide();
#else
    /* No stack or data access after releasing the second processor. */
    __asm__ volatile("movl $0x609,0xfee00300; cli; 1: hlt; jmp 1b" ::: "memory");
    __builtin_unreachable();
#endif
}
