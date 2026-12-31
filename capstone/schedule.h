/* The third process is a static Linux/i386 ELF. No yield instruction,
   checkpoint library or instrumentation is added to that executable. */
extern void preempt_gate(void);
extern volatile u32 irq;
static void run_native(unsigned g) {
    struct native *app=&h->app;
    struct cpu *p=&app->regs;
    const u32 user_base=ROLE?0x10f0000u:0x8f0000u;
    segment(3,user_base,0x10f,0xc0fa00);
    segment(4,user_base,0x10f,0xc0f200);
#ifdef STANDALONE
    /* Independent of board speed. The debug trap counts instructions,
       so a fast CPU cannot finish the finite workload before swap 100. */
    gate(1,preempt_gate);
    unsigned budget=1301+(g*109)%1103;
#else
    gate(32,preempt_gate);
#endif
#ifdef PAYLOAD
    if(!g) print("timer after 16384 bytes\n");
#endif
    if(!g) native_start(app);
    else {
        print("resume "); number(g); print(" pc "); number(p->pc);
        print(" sp "); number(p->sp); print("\n");
    }
#ifdef STANDALONE
    if(g==1) { print("partial-output "); number(app->emitted); print("\n"); }
#endif
    /* A one-shot PIT interrupts unmodified code. Syscalls go through
       vector 128. Only the last generation may drain the task to exit. */
    int final=g+1==ROUNDS;
    for(unsigned calls=0;calls<4096;calls++) {
        if (p->cs!=27 || p->ss!=35 || p->sp<0x10000 || p->sp>0x110000 ||
            p->pc<0x10000 || p->pc>=0x110000) stop("fail native frame");
#ifdef STANDALONE
        p->flags=(p->flags&~0x300u)|((final || app->emitted<16384)?0u:0x100u);
        irq=0;
        launch(p);
#else
        int armed=!final;
#ifdef PAYLOAD
        if(app->emitted<16384) armed=0;
#endif
        p->flags=(p->flags&~0x200u)|(armed?0x200u:0u);
        irq=0;
        if(armed) arm_deadline(19+(g*7)%37);
        launch(p);
        if(armed) disarm();
#endif
        if(p->cs!=27 || p->ss!=35) stop("fail preempt privilege");
        if(irq) {
#ifdef STANDALONE
            if(irq!=1 || final) stop("fail unexpected debug trap");
            if(--budget) continue;
            print("trap1 ");
#else
            if(irq!=32 || final) stop("fail unexpected interrupt");
            print("irq0 ");
#endif
            number(g+1); print(" pc "); number(p->pc);
            print(" sp "); number(p->sp); print("\n");
            return;
        }
        if(native_syscall(app)) {
            if(!final) stop("fail native exited early");
            return;
        }
    }
    stop("fail syscall limit");
}
