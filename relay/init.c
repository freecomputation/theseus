// Linux PID 1. No shared Rust code or state layout.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <termios.h>
#include <unistd.h>
#include <sys/utsname.h>
#include <string.h>

typedef uint32_t u32;
typedef uint64_t u64;
static u32 g, c, stream, sum, history, left;

static u32 gethex(int n) {
    u32 x=0;
    while(n--) {
        int b=getchar();
        if (b>='0' && b<='9') b-='0';
        else if(b>='a' && b<='f') b-='a'-10;
        else abort();
        x=x*16+b;
    }
    return x;
}

static unsigned width(unsigned k) { return k<7?k+1:8; }
static u64 encode(void) {
    if(!g || g==101) return 0;
    u64 index=(c-g)&7;
    for(unsigned k=2-(g&1);k<g;k+=2) index+=width(k);
    u64 rank=(index<<32)|stream, w=(u64)(g&1)<<48;
    unsigned check=(g&1)*48;
    for(int i=1;i<=47;i++) if(i&(i-1)) {
        if(rank&1) { w|=1ULL<<(i-1); check^=i; }
        rank>>=1;
    }
    for(int i=1;i<=32;i*=2) if(check&i) w|=1ULL<<(i-1);
    return w|((u64)__builtin_parityll(w)<<47);
}

static int install(void) {
    u64 w=0,rank=0;
    for(int i=0;i<7;i++) w|=(u64)gethex(2)<<(8*i);
    if(w>>49) return 0;
    unsigned syn=0;
    for(int i=1;i<=49;i++) if(w>>(i-1)&1) syn^=i==49?48:i==48?0:i;
    if(__builtin_parityll(w)) {
        if(syn>48) return 0;
        unsigned i=syn==0?48:syn==48?49:syn;
        w^=1ULL<<(i-1);
    } else if(syn) return 0;
    for(int i=47;i>=1;i--) if(i&(i-1)) rank=2*rank+((w>>(i-1))&1);
    stream=(u32)rank;
    u32 j=rank>>32;
    for(g=2-(w>>48);g<=100;g+=2) {
        if(j<width(g)) break;
        j-=width(g);
    }
    if(g>100) return 0;
    c=(g+j)%8;
    left=1000; sum=history=0;
    for(unsigned i=0;i<10*g;i++) { sum+=left--; history^=sum; }
    return 1;
}

static void report(void) {
    int done=g==101;
    printf("T %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\n",
           g,done?4003:40*g,done?6:g?4:0,done,done||!g?0:left+1,g!=0,sum,history,stream,c,
           (u32)(encode()>>32),(u32)encode());
}

int main(void) {
    struct termios t;
    if(tcgetattr(0,&t)) return 1;
    cfmakeraw(&t);
    if(tcsetattr(0,TCSANOW,&t)) return 1;
    setbuf(stdout,NULL);
    struct utsname u;
    uname(&u);
    printf("LINUX %s\n",u.release);
    int active=0;
    for(;;) {
        unsigned op=gethex(1);
        if(op==0) { active=1; g=c=sum=history=stream=0; left=1000; }
        else if(op==1) {
            active=install();
            if(!active) { puts("INVALID"); continue; }
        } else if(op==2) {
            active=0; g=c=sum=history=stream=left=0; puts("EMPTY"); continue;
        } else {
            if(!active || g>=101) abort();
            u32 x=gethex(8),cmd=gethex(1);
            stream=((stream<<5)|(stream>>27))^(x+g);
            if(++g<=100) for(int i=0;i<10;i++) { sum+=left--; history^=sum; }
            c=(c+1+cmd)&7;
            if(op==4) stream^=1;
        }
        report();
    }
}
