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
    gate(32,preempt_gate);
    if(!g) native_start(app);
    else {
        print("resume "); number(g); print(" pc "); number(p->pc);
        print(" sp "); number(p->sp); print("\n");
    }
    /* A one-shot PIT interrupts unmodified code. Syscalls go through
       vector 128. Only the last generation may drain the task to exit. */
    int final=g+1==ROUNDS;
    for(unsigned calls=0;calls<4096;calls++) {
        if (p->cs!=27 || p->ss!=35 || p->sp<0x10000 || p->sp>0x110000 ||
            p->pc<0x10000 || p->pc>=0x110000) stop("fail native frame");
        p->flags=(p->flags&~0x200u)|(final?0u:0x200u);
        irq=0;
        if(!final) arm_deadline(19+(g*7)%37);
        launch(p);
        if(!final) disarm();
        if(p->cs!=27 || p->ss!=35) stop("fail preempt privilege");
        if(irq) {
            if(irq!=32 || final) stop("fail unexpected interrupt");
            print("irq0 "); number(g+1); print(" pc "); number(p->pc);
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
