/* One publication per boot. Only the successful claimant can continue.
   The claim itself acknowledges startup. No takeover after commitment. */
#define OWNER (*(volatile u32 *)(BASE+0xf7000))
#define DENIED (*(volatile u32 *)(BASE+0xf7004))
enum { OPEN=0, AP=1, BSP=2 };

static int claim(u32 who) {
    u32 expected=OPEN;
    return __atomic_compare_exchange_n(&OWNER,&expected,who,0,
                                       __ATOMIC_SEQ_CST,__ATOMIC_SEQ_CST);
}

static void enter_ap(void) {
#if START_MODE == 2
    /* Force a genuine losing attempt after fallback. */
    while (OWNER==OPEN) __asm__ volatile("pause");
#endif
    if (!claim(AP)) {
        DENIED=1;
        halt();
    }
}

static void decide(void) {
    uint64_t start=ticks();
    while (OWNER==OPEN && ticks()-start<600000000ull)
        __asm__ volatile("pause");
    if (!claim(BSP)) halt();
#if START_MODE == 2
    /* Test witness only. Fail the trial if CPU 1 never reaches the gate. */
    start=ticks();
    while (!DENIED && ticks()-start<2400000000ull)
        __asm__ volatile("pause");
    if (!DENIED) fail("missing late attempt");
    text("fence-denied 1\n");
#endif
    text("autonomous-active 0\n");
}
