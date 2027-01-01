/* COM1 and COM3 are linked inside the disposable PC before either OS
   starts. CPU 0 consumes complete lines from the Linux serial console. */
#define CONSOLE_RX 0x3e8

static void observe_for(uint64_t cycles) {
    uint64_t start=ticks();
    while (ticks()-start<cycles) __asm__ volatile("pause");
}

static int stopped_line(const char *s, unsigned n) {
    static const char end[]="] reboot: System halted";
    unsigned i=1;
    if (n<sizeof(end)+8 || s[0]!='[') return 0;
    while (i<n && s[i]==' ') i++;
    unsigned start=i;
    while (i<n && s[i]>='0' && s[i]<='9') i++;
    if (i==start || i>=n || s[i++]!='.' || n-i!=6+sizeof(end)-1) return 0;
    for (unsigned k=0;k<6;k++) if (s[i+k]<'0' || s[i+k]>'9') return 0;
    return same(s+i+6,end,sizeof(end)-1);
}

static void shutdown_record(const u8 *bar) {
    static const char release[]="autonomous-release ";
    static const char request[]="retirecpu-halt linux";
    const volatile u32 *commit=(const volatile u32 *)bar;
    char line[192], expected[65];
    unsigned used=0, phase=0;
    uint64_t start=0;
    for (;;) {
        if (!start && commit[0]==0x55504354 && commit[1]==0x31303030) start=ticks();
        if (start && ticks()-start>24000000000ull) fail("console timeout");
        u8 status=in(CONSOLE_RX+5);
        if (status&0x1e) fail("uart");
        if (!(status&1)) {
            __asm__ volatile("pause");
            continue;
        }
        char ch=in(CONSOLE_RX);
        if (ch!='\n') {
            if (used<sizeof(line)) line[used++]=ch;
            continue;
        }
        unsigned n=used;
        used=0;
        if (n==sizeof(line)) {
            if (phase) fail("long shutdown line");
            continue;
        }
        if (n && line[n-1]=='\r') n--;
        if (n>=sizeof(release)-1 && same(line,release,sizeof(release)-1)) {
            if (phase || !start || n!=sizeof(release)-1+64) fail("release order");
            u8 hash[32];
            digest(bar+8,472,hash);
            hex(expected,hash,32);
            if (!same(hash,bar+480,32) || !same(line+sizeof(release)-1,expected,64))
                fail("release digest");
            phase=1;
        } else if (n==sizeof(request)-1 && same(line,request,n)) {
            if (phase!=1) fail("missing release");
            phase=2;
        } else if (stopped_line(line,n)) {
            if (phase!=2) fail("halt order");
            text("autonomous-halt "); text(expected); text("\n");
            /* The printk precedes the hardware halt. Allow the terminal
               instructions to drain, then recheck the committed header. */
            observe_for(1200000000ull);
            char again[65];
            hex(again,bar+480,32);
            if (!same(again,expected,64)) fail("release changed");
            return;
        } else if (phase) fail("shutdown sequence");
    }
}
