/* One long-mode application. Only the AP's private 2 MiB are mapped in
   supervisor mode. The application sees just its runtime, fixture and arena.
   FRAME is left intact so the observer can compare it after execution. */
extern const u8 profile[], utility[];
extern void enter64(void);
#define ROOT (BASE+0x30000)
#define SCRATCH ((u8 *)(BASE+0xc0000))
#ifdef RECLAIM
/* PTEs for the user arena now point into former Linux RAM. */
#define ACTIVE ((u8 *)NEW_ARENA)
#else
#define ACTIVE ((u8 *)(BASE+0x100000))
#endif

static void resume_cksum(void) {
    const uint64_t *words=(const uint64_t *)FRAME;
    if (!same(FRAME,"THESEUS1",8) || words[9]!=32768 || words[11]!=1 ||
        words[13]!=0x602a9f || words[30]!=35) fail("native state");

    clear(SCRATCH,4096);
    clear(ACTIVE,0xa0000);
    clear((void *)(BASE+0xd0000),0x10000);
    copy((void *)(BASE+0xd0000),profile,0x3020);
    copy((void *)(BASE+0xe0000),utility,0x8000);
    /* argc=4 selects resume + final input in the unmodified profile. */
    *(uint64_t *)(ACTIVE+0x9ff00)=4;

    uint64_t *pml4=(void *)ROOT, *pdpt=pml4+512, *pd=pdpt+512;
    uint64_t *rt=pd+512, *app=rt+512;
    clear(pml4,5*4096);
    pml4[0]=(u32)pdpt|7;
    pdpt[0]=(u32)pd|7;
    pd[BASE>>21]=BASE|0x83;
    pd[2]=(u32)rt|7;
    pd[3]=(u32)app|7;
    const uint64_t rw=(1ull<<63)|7;
    for (unsigned i=0;i<3;i++) rt[1+i]=(BASE+0xd0000+i*4096)|5;
    rt[256]=(BASE+0xd3000)|rw;
    for (unsigned i=0;i<8;i++) app[i]=(BASE+0xe0000+i*4096)|5;
    for (unsigned i=0;i<160;i++) app[8+i]=((u32)ACTIVE+i*4096)|rw;
    enter64();

    const u32 *v=(const u32 *)SCRATCH;
    const uint64_t *a=(const uint64_t *)ACTIVE;
    u32 count=v[9];
    if (v[7] || v[8]!=32768 || count<8 || count>17 ||
        v[10]!=1 || v[11]!=1 || a[9]!=65536 || a[10]!=count ||
        !same(SCRATCH+64+count-7," 65536\n",7)) fail("native exit");
    for (unsigned i=0;i<count-7;i++)
        if (SCRATCH[64+i]<'0' || SCRATCH[64+i]>'9') fail("native output");
    text("retirecpu-cksum theseus ");
    text((char *)SCRATCH+64);
}
