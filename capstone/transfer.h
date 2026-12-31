/* No resident recovery code. Until commit, the previous kernel owns all
   externally visible state, including its stack and a private mailbox.
   Alpha exports direct bytes; beta exports them in reverse order. */
#define MAIL(addr) ((struct mail *)((addr)+0x19000u))
struct mail {
    u32 generation,attempt,back;
    u8 wire[sizeof(struct handoff)];
    u8 sum[32];
};
_Static_assert(sizeof(struct mail)<=4096,"mailbox exceeds one page");
_Static_assert(sizeof(struct handoff)<=4096,"private state exceeds one page");
extern void invalid_opcode(void),deadline(void),return_path(void);
extern void enter_candidate(u32 target);
static void gate(unsigned n,void (*handler)(void)) {
    idt[n][0]=0x80000|((u32)handler&65535);
    idt[n][1]=0x8e00|((u32)handler&0xffff0000);
}
static inline void arm_deadline(unsigned ticks) {
    /* Private guest PIC, only timer IRQ0 allowed. */
    out(0x20,0x11); out(0xa0,0x11);
    out(0x21,32); out(0xa1,40);
    out(0x21,4); out(0xa1,2);
    out(0x21,1); out(0xa1,1);
    out(0x21,0xff); out(0xa1,0xff);
    out(0x43,0x30);
    out(0x40,ticks&255); out(0x40,ticks>>8);
    out(0x21,0xfe);
}
static void disarm(void) {
    out(0x21,0xff); out(0x20,0x20);
}
void reject(unsigned cause) __attribute__((noreturn));
void reject(unsigned cause) {
    __asm__ volatile("cli; cld":::"memory");
    disarm();
    struct mail *m=MAIL(TARGET);
    print("reject "); number(m->generation); print(" vector "); number(cause); print("\n");
    if(m->back<TARGET || m->back>=TARGET+IMAGE) stop("fail return path");
    __asm__ volatile("jmp *%0"::"r"(m->back):"memory");
    __builtin_unreachable();
}
static void adopt(void) {
    struct mail *m=MAIL(TARGET);
    u8 v[32];
    digest(m,(u32)m->sum-(u32)m,v);
    if(!same(v,m->sum,32)) reject(255);
    for(unsigned i=0;i<sizeof(*h);i++)
        ((u8 *)h)[i]=m->wire[ROLE ? i : sizeof(*h)-1-i];
    if(h->completed!=m->generation) reject(254);
    gate(6,invalid_opcode); gate(32,deadline);
    /* A candidate may fail after installing its own CPU tables. Nothing
       outside this slot is mutated until the acceptance checks pass. */
#ifdef INJECT
    if(!m->attempt && m->generation==1) __asm__ volatile("ud2");
    if(!m->attempt && m->generation==2) {
        arm_deadline(65535);
        for(;;) __asm__ volatile("sti; hlt");
    }
#endif
    print("adopt "); number(m->generation); print(" owner "); number((u32)h);
    print(" attempt "); number(m->attempt); print("\n");
}
static void transfer(void) __attribute__((noreturn));
static void transfer(void) {
    struct mail *m=MAIL(BASE);
    for(unsigned attempt=0;attempt<2;attempt++) {
        clear(m,sizeof(*m));
        m->generation=h->completed;
        m->attempt=attempt;
        m->back=(u32)return_path;
        for(unsigned i=0;i<sizeof(*h);i++)
            m->wire[ROLE ? sizeof(*h)-1-i : i]=((u8 *)h)[i];
        digest(m,(u32)m->sum-(u32)m,m->sum);
#ifdef INJECT
        if(!attempt && m->generation==3) m->wire[0]^=1;
#endif
        clear((void *)TARGET,2*IMAGE);
        copy((void *)TARGET,(const void *)(0x110000+(1-ROLE)*IMAGE),IMAGE);
        verify_image(TARGET,1-ROLE);
        print("jump "); number(TARGET); print("\n");
        enter_candidate(TARGET);
        /* Only rejection gets back here. Restore the outgoing tables,
           recheck the frozen state and retry from the pristine image. */
        install();
#if ROLE
        paging();
#endif
        seal(1);
        print("rollback "); number(h->completed); print(" to " NAME "\n");
    }
    stop("fail exhausted recovery");
}
