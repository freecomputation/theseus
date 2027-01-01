/* Exercise the guest's actual selection routine in an aligned host buffer. */
#include <assert.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
typedef unsigned char u8;
struct header { u8 bytes[512]; };
static _Alignas(4096) u8 arena[0xf7000];
#define BASE arena
#define BACK ((struct header *)(BASE+0xf1000))
#define SLOT_FAULT 0
#define copy memcpy
#define same(a,b,n) (memcmp(a,b,n)==0)
static jmp_buf stop;
static void fail(const char *why) {
    assert(!strcmp(why,"no matching pair"));
    longjmp(stop,1);
}
#include "slots.h"

int main(void) {
    struct header good;
    for(unsigned i=0;i<512;i++) good.bytes[i]=(u8)(17*i+3);
    copy(BACK,&good,512);
    replicate();
    struct header *all[]={BACK,SECOND,THIRD};
    for(unsigned i=0;i<3;i++)
        for(unsigned b=0;b<4096;b++) {
            ((u8 *)all[i])[b/8]^=1u<<(b%8);
            recover();
            for(unsigned j=0;j<3;j++) assert(same(all[j],&good,512));
        }
    ((u8 *)BACK)[0]^=1;
    ((u8 *)SECOND)[1]^=1;
    if(!setjmp(stop)) {
        recover();
        return 1;
    }
    puts("12288 single-bit repairs and one refusal passed");
    return 0;
}
