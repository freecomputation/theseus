/* Single-CPU BIOS console for the Theseus ring-3 CCM interpreter. */
#include "platform.h"

#define COM 0x3f8
#define TASK 0x40000u
#define DATA ((u32 *)(TASK+4096))
#define SAVED ((void *)0x50000u)
extern const u8 _binary_task_bin_start[], _binary_task_bin_end[];
static struct cpu current, saved;
static unsigned position;
static int have_save;
static int have_serial;
static volatile u16 *const screen=(volatile u16 *)0xb8000;

static void emit(u8 c) {
    if (have_serial && c=='\n') put(COM,'\r');
    if (have_serial) put(COM,c);
    if (c=='\n') position+=80-position%80;
    else if (c=='\b') {
        if (position) screen[--position]=0x0720;
        if (have_serial) { put(COM,' '); put(COM,'\b'); }
    } else screen[position++]=0x0700|c;
    if (position>=2000) {
        for (unsigned i=0;i<1920;i++) screen[i]=screen[i+80];
        for (unsigned i=1920;i<2000;i++) screen[i]=0x0720;
        position-=80;
    }
    out(0x3d4,14); out(0x3d5,position>>8);
    out(0x3d4,15); out(0x3d5,position);
}
static void write(const char *s) { while (*s) emit(*s++); }
static void decimal(u32 n) {
    if (n>=10) decimal(n/10);
    emit('0'+n%10);
}
static u8 input(void) {
    static const char keys[]="\0\0" "1234567890-=\b\tqwertyuiop[]\n\0asdfghjkl;'\x60\0\\zxcvbnm,./\0*\0 ";
    static int cr;
    for (;;) {
        if (have_serial && (in(COM+5)&1)) {
            u8 c=in(COM);
            int skip=cr && c=='\n';
            cr=c=='\r';
            if (!skip) return cr?'\n':c;
        }
        if (in(0x64)&1) {
            u8 k=in(0x60);
            if (k<sizeof(keys) && keys[k]) return keys[k];
        }
        __asm__ volatile("pause");
    }
}
static int equal(const char *a,const char *b) {
    while (*a && *a==*b) { a++; b++; }
    return *a==*b;
}
static void reset(void) {
    static const u8 program[]={1,0,3,232, 1,1,0,1, 2,2,0,0, 4,3,2,0,
                               3,0,1,0, 5,0,0,2, 7,0,0,0};
    clear((void *)TASK,20480);
    copy((void *)TASK,_binary_task_bin_start,_binary_task_bin_end-_binary_task_bin_start);
    copy(DATA+16,program,sizeof(program));
    current=(struct cpu){.cs=27,.ss=35,.flags=2,.sp=16384};
}
static void status(void) {
    write("step "); decimal(current.edi);
    write("  pc "); decimal(current.esi);
    write("  sum "); decimal(DATA[2]);
    write(DATA[4]?"  complete\n":"  ready\n");
}
static void execute(int once) {
    while (!DATA[4]) {
        u32 expected=current.edi+777;
        dispatch(&current,TASK);
        if (expected>4003) expected=4003;
        if (current.edi!=expected || DATA[4]!=(expected==4003) ||
            (DATA[4] && (DATA[2]!=500500 || current.esi!=6)))
            stop("fail CCM state");
        if (once) break;
    }
    status();
}
void kernel(void) {
    have_serial=in(COM+5)!=0xff;
    if (have_serial) serial(COM);
    install();
    reset();
    write("Theseus  i386\nFree Computation\n\nType help for commands.\n");
    for (;;) {
        char cmd[64];
        unsigned n=0;
        int overflow=0;
        write("theseus> ");
        for (;;) {
            u8 c=input();
            if (c=='\n') { emit(c); break; }
            if (overflow) continue;
            if (c=='\b' || c==127) {
                if (n) { n--; emit('\b'); }
            } else if (c>=32 && c<=126) {
                if (n==sizeof(cmd)-1) { overflow=1; continue; }
                if (c>='A' && c<='Z') c+='a'-'A';
                cmd[n++]=c;
                emit(c);
            }
        }
        cmd[n]=0;
        if (overflow) { write("line too long\n"); continue; }
        if (!n) continue;
        if (equal(cmd,"help"))
            write("status   show CCM registers and sum\n"
                  "step     execute up to 777 instructions\n"
                  "run      continue to completion\n"
                  "save     copy registers and data to RAM\n"
                  "restore  reload the saved state\n"
                  "reset    restart the task, keeping the save\n"
                  "reboot   restart the machine\n"
                  "halt     stop the CPU\n");
        else if (equal(cmd,"status")) status();
        else if (equal(cmd,"step")) execute(1);
        else if (equal(cmd,"run")) execute(0);
        else if (equal(cmd,"reset")) { reset(); status(); }
        else if (equal(cmd,"save")) {
            saved=current; copy(SAVED,DATA,16384); have_save=1;
            write("saved "); status();
        } else if (equal(cmd,"restore")) {
            if (!have_save) { write("no saved state\n"); continue; }
            current=saved; copy(DATA,SAVED,16384);
            write("restored "); status();
        } else if (equal(cmd,"reboot")) {
            while (in(0x64)&2) {}
            out(0x64,0xfe);
            for (;;) __asm__ volatile("hlt");
        } else if (equal(cmd,"halt")) {
            write("halted\n");
            for (;;) __asm__ volatile("cli; hlt");
        } else write("unknown command\n");
    }
}
