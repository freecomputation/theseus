// Linux PID 1 for the generated transition tables.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <termios.h>
#include <sys/utsname.h>
#include "tables.h"

static unsigned read_hex(int n) {
    unsigned x=0;
    while(n--) {
        int b=getchar();
        if(b>='0' && b<='9') b-='0';
        else if(b>='a' && b<='f') b-='a'-10;
        else abort();
        x=x*16+b;
    }
    return x;
}

static const uint16_t *profile;
static unsigned state;
static int dispatch(void) {
    unsigned op=read_hex(1);
    if(op==0) {
        unsigned id=read_hex(2);
        if(id>=NUM) return -1;
        profile=data+5*id;
        state=*profile;
        return 0;
    }
    if(op==3) {
        unsigned id=read_hex(2);
        unsigned r=read_hex(2);
        unsigned z=read_hex(2);
        unsigned code=read_hex(2);
        if(id>=NUM) return -1;
        profile=data+5*id;
        const uint16_t *entry=data+profile[3];
        for(unsigned i=0;i<profile[4];i++,entry+=4) {
            if(entry[0]==r && entry[1]==z && entry[2]==code) {
                state=entry[3];
                return 0;
            }
        }
        return -1;
    }
    if(op==1) {
        unsigned cmd=read_hex(2);
        if(!profile || cmd>=(profile[1]-1u)/2) return -1;
        const uint16_t *step=data+profile[2]+profile[1]*state+1+cmd*2;
        state=*step;
        return step[1];
    }
    if(op==2 && profile) {
        unsigned code=data[profile[2]+state*profile[1]];
        profile=NULL;
        state=0;
        if(code!=65535) return (int)code;
    }
    return -1;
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
    for(;;) {
        int reply=dispatch();
        if(reply<0) {profile=NULL; state=0; puts("INVALID");}
        else printf("R %08x\n",(unsigned)reply);
    }
}
