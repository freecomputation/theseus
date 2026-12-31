/* A narrow system call profile for one trusted, static Linux i386 ELF.
 * All pointers in the user frame are Linux virtual addresses. The CPU
 * segment base translates them to the same physical backing on each OS. */
#define APP_START 0x10000u
#define APP_LIMIT 0x110000u
#define APP_RAM ((u8 *)0x900000)
#define APP_ELF ((const u8 *)0x160000)
#define APP_INPUT ((const u8 *)0x180000)
#define APP_OUTPUT ((u8 *)0xa00000)
#define APP_SIZE 131072u
struct native {
    struct cpu regs;
    u32 consumed, emitted;
};
struct native_manifest {
    u32 length, out_length;
    u8 elf[32], input[32], output[32];
};
#define APP_META ((const struct native_manifest *)0x17f000)
struct elf32 {
    u8 ident[16];
    uint16_t type, machine;
    u32 version, entry, phoff, shoff, flags;
    uint16_t ehsize, phsize, count, shsize, sections, names;
};
struct load32 { u32 type,offset,address,physical,filesz,memsz,flags,align; };
static u8 *native_ptr(u32 va, u32 n) {
    if (va<APP_START || va>=APP_LIMIT || n>APP_LIMIT-va) stop("fail native address");
    return APP_RAM+(va-APP_START);
}
static void native_start(struct native *app) {
    const struct elf32 *e=(const void *)APP_ELF;
    u32 n=APP_META->length;
    u8 hash[32];
    char text[65];
    if (n<sizeof(*e) || n>0x1f000) stop("fail native size");
    digest(APP_ELF,n,hash);
    if (!same(hash,APP_META->elf,32)) stop("fail native elf");
    digest(APP_INPUT,APP_SIZE,hash);
    if (!same(hash,APP_META->input,32)) stop("fail native input");
    if (!same(e->ident,"\177ELF\1\1\1",7) || e->machine!=3 || e->type!=2 ||
        e->ehsize!=sizeof(*e) || e->phsize!=sizeof(struct load32) ||
        !e->count || e->count>16 || e->phoff>n || e->count*e->phsize>n-e->phoff)
        stop("fail native header");
    clear(APP_RAM,APP_LIMIT-APP_START);
    const struct load32 *ph=(const void *)(APP_ELF+e->phoff);
    unsigned executable=0;
    for (unsigned i=0;i<e->count;i++) {
        const struct load32 *p=ph+i;
        if (p->type==0x6474e551u) continue; /* PT_GNU_STACK */
        if (p->type!=1 || p->filesz>p->memsz || p->offset>n || p->filesz>n-p->offset)
            stop("fail native segment");
        u8 *dst=native_ptr(p->address,p->memsz);
        copy(dst,APP_ELF+p->offset,p->filesz);
        if ((p->flags&1) && e->entry>=p->address && e->entry-p->address<p->filesz)
            executable++;
    }
    if (executable!=1) stop("fail native entry");
    *app=(struct native){.regs={.cs=27,.ss=35,.flags=2,.pc=e->entry,.sp=APP_LIMIT-64}};
    u32 *stack=(u32 *)native_ptr(app->regs.sp,64);
    stack[0]=1; /* argc, argv[0], null argv, null environ, AT_NULL */
    stack[1]=app->regs.sp+32;
    copy(stack+8,"zpipe",6);
    hex(text,APP_META->elf,32);
    print("native-start elf "); print(text);
    hex(text,APP_META->input,32);
    print(" input "); print(text); print("\n");
}
static int native_syscall(struct native *app) {
    struct cpu *r=&app->regs;
    u32 n=r->edx;
    if (r->eax==3 && r->ebx==0) {
        if (app->consumed>APP_SIZE) stop("fail native offset");
        if (n>APP_SIZE-app->consumed) n=APP_SIZE-app->consumed;
        copy(native_ptr(r->ecx,n),APP_INPUT+app->consumed,n);
        app->consumed+=n;
    } else if (r->eax==4 && r->ebx==1) {
        if (app->emitted>0x30000u || n>0x30000u-app->emitted) stop("fail native write");
        copy(APP_OUTPUT+app->emitted,native_ptr(r->ecx,n),n);
        app->emitted+=n;
    } else if (r->eax==1 && !r->ebx) {
        u8 hash[32];
        char text[65];
        if (app->consumed!=APP_SIZE || app->emitted!=APP_META->out_length ||
            app->emitted>0x30000u) stop("fail native lengths");
        digest(APP_OUTPUT,app->emitted,hash);
        if (!same(hash,APP_META->output,32)) stop("fail native result");
        hex(text,hash,32);
        print("native-exit bytes "); number(app->emitted);
        print(" sha256 "); print(text); print("\n");
        return 1;
    } else stop("fail native syscall");
    r->eax=n;
    return 0;
}
