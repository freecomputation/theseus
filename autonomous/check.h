/* Check every CCM register at the two boundaries, independently of Linux
   and of the ring 3 interpreter. This applies only to the pinned program. */
static void checkpoint(const struct header *h, unsigned steps) {
    const u8 *s=h->snapshot;
    u8 hash[32];
    unsigned n=(h->program[2]<<8)|h->program[3];
    if (n<1000 || n>4096) fail("size");
    digest(s,104,hash);
    if (!same(s,"TCCM0001",8) || !same(s+104,hash,32)) fail("snapshot");
    digest(h->program,28,hash);
    if (!same(s+8,hash,32) || big(s+56) || big(s+60)!=steps ||
        big(s+64)!=(steps==777?5:2) || big(s+68)) fail("position");
    u32 r[4]={n,1,0,0};
    unsigned count=(steps==777)?194:388;
    while (count--) {
        r[2]+=r[0]--;
        r[3]^=r[2];
    }
    for (unsigned i=0;i<4;i++)
        if (big(s+72+i*8) || big(s+76+i*8)!=r[i]) fail("live registers");
    if (steps==1554 && h->native) {
        digest(FRAME,FRAME_SIZE,hash);
        if (!same(hash,h->frame_hash,32)) fail("saved frame");
    }
}

static void before_start(const struct header *saved) {
    static const char vector[]="492d91e5943411905b1cc22b3e1e8be194881e1b1ddf3184474e7df595f86f63";
    u8 hash[32];
    char actual[65];
    digest((const u8 *)0x9000,88,hash);
    hex(actual,hash,32);
    if (!same(actual,vector,64)) fail("startup vector");
    digest((const u8 *)saved+8,472,hash);
    if (!same(hash,saved->hash,32)) fail("staged header");
    checkpoint(saved,1554);
}

/* Keep the source on the live supervisor stack until a byte-for-byte
   readback succeeds. Do not derive the seal from the destination. */
static void publish(struct header *live) {
    u8 *refused=(u8 *)(BASE+0xf3000);
    clear(refused,512);
    digest((const u8 *)live+8,472,live->hash);
    for (unsigned attempt=0;attempt<2;attempt++) {
        copy(BACK,live,sizeof(*live));
        __asm__ volatile("" ::: "memory");
#ifdef DAMAGED_COPY
        if (!attempt) ((volatile u8 *)BACK)[103]^=1;
#endif
        if (same(BACK,live,sizeof(*live))) {
            before_start(BACK);
            return;
        }
        copy(refused,BACK,sizeof(*live));
        text("autonomous-retry 0\n");
    }
    fail("no intact copy");
}
