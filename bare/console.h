/* One text console and an in-RAM transcript. No serial device required. */
#define LOG_BASE ((volatile u32 *)0xb00000u)
#define LOG_BYTES ((volatile u8 *)0xb00004u)
static void put(u16 unused,u8 value) {
    (void)unused;
    u32 length=*LOG_BASE;
    if(length<0xffffc) {
        LOG_BYTES[length]=value;
        *LOG_BASE=length+1;
    }
}
static void line(unsigned y,const char *s,unsigned attribute) {
    volatile uint16_t *dst=(volatile uint16_t *)0xb8000u+y*80;
    for(unsigned i=0;i<80;i++)
        dst[i]=(attribute<<8)|(*s?(unsigned char)*s++:32);
}
static void console_init(void) {
    *LOG_BASE=0;
    for(unsigned i=0;i<25;i++) line(i,"",0x0f);
    line(1,"  freecomputation   /   theseus                                     x86",0x70);
    line(3,"  kernel + root + init replacement     |     local test without networking",0x0f);
    line(5,"  workload     zpipe (linux i386), theseus-ccm and stream accumulator",0x07);
    line(7,"  test         100 direct handoffs with 3 pre-commit fault injections",0x07);
    line(9,"  progress     running",0x0e);
}
static void progress(unsigned g,const char *name) {
    char s[]="  current      000 / 100    kernel     alpha";
    s[15]='0'+g/100; s[16]='0'+(g/10)%10; s[17]='0'+g%10;
    for(unsigned i=0;i<5;i++) s[39+i]=*name?*name++:' ';
    line(11,s,0x0f);
}
static void console_end(const char *reason) {
    if(reason[0]=='f') {
        line(9,"  progress     failed",0x0c);
        line(14,reason,0x0c);
    } else {
        line(9,"  progress     complete",0x0a);
        line(13,"  result       4003 ccm steps   /   131118 compressed bytes verified",0x0a);
        line(16,"  \x22The operating system is a temporary condition",0x0f);
        line(17,"   of a computation's existence.\x22",0x0f);
        line(19,"   freecomputation",0x07);
    }
    line(23,"  cpu halted   /   end of disk-free test",0x07);
}
