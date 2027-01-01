/* Single publication, two parked/active CPUs, no concurrent writer.
   The previous handoff reserves f0000..f3fff. Keep three pre-vote
   images for the read-only observer, separate from the working copies. */
#define SECOND ((struct header *)(BASE+0xf4000))
#define THIRD  ((struct header *)(BASE+0xf5000))
#define TRACE  ((u8 *)(BASE+0xf6000))
#define BARRIER() __asm__ volatile("" ::: "memory")

static void replicate(void) {
    copy(SECOND,BACK,512);
    copy(THIRD,BACK,512);
    BARRIER();
    if (!same(SECOND,BACK,512) || !same(THIRD,BACK,512)) fail("replication");
}

static void recover(void) {
    struct header *slots[3]={BACK,SECOND,THIRD};
    /* Test-only corruption after AP entry, before the first read. */
#if SLOT_FAULT >= 1 && SLOT_FAULT <= 3
    ((volatile u8 *)slots[SLOT_FAULT-1])[103]^=1;
#elif SLOT_FAULT == 4
    ((volatile u8 *)BACK)[103]^=1;
    ((volatile u8 *)SECOND)[104]^=1;
#endif
    BARRIER();
    for (unsigned i=0;i<3;i++) copy(TRACE+512*i,slots[i],512);
    const struct header *winner=BACK;
    if (!same(BACK,SECOND,512) && !same(BACK,THIRD,512)) {
        if (!same(SECOND,THIRD,512)) fail("no matching pair");
        winner=SECOND;
    }
    for (unsigned i=0;i<3;i++)
        if (slots[i]!=winner) copy(slots[i],winner,512);
    BARRIER();
    if (!same(BACK,SECOND,512) || !same(BACK,THIRD,512)) fail("repair");
    /* Caller still verifies the header, registers and native frame. */
}
