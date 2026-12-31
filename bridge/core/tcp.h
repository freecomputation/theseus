/* Bridge the Go endpoint's WIRETCP1 checkpoint through the i386 kernel. */
#include "wire.h"

static u32 wire_crc(const u8 *p) {
    u32 crc=~0u;
    for(unsigned n=0;n<51;n++) {
        crc^=p[n];
        for(unsigned j=0;j<8;j++)
            crc=(crc>>1)^((crc&1)?0xedb88320u:0u);
    }
    return ~crc;
}

static void report(const u8 *s,u8 *out) {
    const u8 *previous=s+197;
    if(!same(previous,"WIRETCP1",8) || previous[18]!=1 ||
       wire_crc(previous)!=big(previous+51)) stop("bridge-fail wire record");
    serial(0x2f8);
    struct tcp c={
        .snd=big(previous+10), .rcv=big(previous+14), .completed=1,
        .port=(previous[8]<<8)|previous[9]
    };
    copy(c.challenge,previous+19,32);
    u8 payload[208];
    copy(payload,"BRIDGET1",8);
    copy(payload+8,previous+55,32);
    copy(payload+40,s,136);
    copy(payload+176,c.challenge,32);
    digest(payload,sizeof(payload),out+55);
    char line[111];
    hex(line,out+55,32);
    if(tcp_report(&c,2,"theseus",line)) stop("bridge-fail tcp");
    while(!(in(0x2fd)&64)) {}
    copy(out,previous,10);
    encode(out+10,c.snd);
    encode(out+14,c.rcv);
    out[18]=c.completed;
    copy(out+19,c.challenge,32);
    encode(out+51,wire_crc(out));
    hex(line,out,55);
    print("bridge-wire theseus "); print(line); print("\n");
}
