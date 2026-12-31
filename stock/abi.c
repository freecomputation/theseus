/* stdin-only C locale ABI for the two pinned utilities. The runtime never
   counts words or computes a checksum. Both algorithms run in the fixture. */
#include "../runtime/io.c"
#include <stdarg.h>

static int option_index=1;
static char *option_arg;
static unsigned char streams[1024];

static _Noreturn void unsupported(void) { quit(91); }
static int input_close(int fd) { if(fd) unsupported(); return 0; }
static int no_options(int argc,char **argv,const char *opts) {
    (void)argv; (void)opts;
    if(argc!=1) unsupported();
    return -1;
}
static const char *locale_c(int cat,const char *name) {
    (void)cat; (void)name; return "C";
}
static int space(unsigned int c) { return c==' ' || (c>=9 && c<=13); }
static size_t ascii_char(int *out,const unsigned char *s,size_t n,void *st) {
    (void)st;
    if(!s) return 0;
    if(!n || *s>=128) unsupported();
    if(out) *out=*s;
    return *s!=0;
}
static long input_read(int fd,void *buf,size_t len) {
    if(fd!=0 || !len) unsupported();
    for(;;) {
        long n=read_fd(0,buf,len);
        if(n<0) quit(92);
        if(n || last) { S.consumed+=n; return n; }
        suspend_read();
    }
}
static int emit_char(int c) {
    unsigned char b=c;
    fwrite(&b,1,1,stdout);
    return b;
}
static int flush(void *f) { (void)f;return 0; }
static size_t str_len(const char *s) {size_t n=0;while(s[n])n++;return n;}
static const char *str_last(const char *s,int c) {
    const char *last_match=NULL;
    do { if(*s==c) last_match=s; } while(*s++);
    return last_match;
}
static void ignore_name(const char *s){ (void)s; }
static const char *program_name(void);
static int decimal(uint64_t n,int width) {
    char b[24]; int i=0;
    do { b[i++]='0'+n%10; n/=10; } while(n);
    while(i<width) b[i++]=' ';
    int count=i;
    while(i) emit_char(b[--i]);
    return count;
}
static int print_numbers(const char *fmt,...) {
    va_list args;
    va_start(args,fmt);
    int n=0;
    if(!strcmp(fmt," %7llu")) {
        emit_char(' '); n=1+decimal(va_arg(args,unsigned long long),7);
    } else if(!strcmp(fmt,"%lu %lld")) {
        n=decimal(va_arg(args,unsigned long),0);
        emit_char(' '); n+=1+decimal(va_arg(args,long long),0);
    } else if(!strcmp(fmt,"\n")) {
        emit_char('\n'); n=1;
    } else quit(93);
    va_end(args);
    return n;
}
static void install(size_t offset,uintptr_t address) {
    memcpy(arena.bytes+offset,&address,sizeof(address));
}
#include "profile.h"
static const char *program_name(void){return NAME;}
extern uintptr_t map_fixture(uintptr_t,size_t);
static unsigned char file_data[65536];
int stock_prepare(unsigned long flags) {
    uintptr_t base=(uintptr_t)&arena-SPAN;
    if(map_fixture(base,SPAN)!=base) quit(94);
    int resume=prepare(flags);
    if(!resume) {
        size_t done=0;
        while(done<OFFSET+LENGTH) {
            long n=read_fd(5,file_data+done,OFFSET+LENGTH-done);
            if(n<=0) quit(95);
            done+=n;
        }
        memcpy(arena.bytes+OFFSET+4096-SPAN,file_data+OFFSET,LENGTH);
        S.used=65536;
    }
    bind_imports(base);
    return resume;
}
int main(void) {
    char *argv[]={NAME,NULL};
    int (*run)(int,char **,char **)=(void *)((uintptr_t)&arena-SPAN+ENTRY);
    return run(1,argv,argv+1);
}
