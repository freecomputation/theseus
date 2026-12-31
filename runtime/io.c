/* The runtime owns the stream boundary. No zlib state is interpreted here. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#ifdef STOCK
/* wc uses a large automatic buffer. Reserve the upper 384 KiB. */
#define HEAP_END (128*1024)
#else
#define HEAP_END (384*1024)
#endif
enum { SIZE = 512*1024 };
struct saved {
    char magic[8];
    uintptr_t sp, regs[6];
    size_t used, consumed, emitted, generation;
    int eof;
};
union image {
    struct saved state;
    unsigned char bytes[SIZE];
};
#ifdef STOCK
extern union image arena;
#else
union image arena __attribute__((aligned(4096)));
#endif
unsigned char scratch[16384] __attribute__((aligned(16)));
static int last;
#define S arena.state

extern long read_fd(int,void *,size_t);
extern long write_fd(int,const void *,size_t);
extern void suspend_read(void);
extern _Noreturn void quit(int);
FILE *stdin=(FILE *)1, *stdout=(FILE *)2, *stderr=(FILE *)3;

void *memcpy(void *dst,const void *src,size_t n) {
    unsigned char *d=dst;
    const unsigned char *s=src;
    while(n--) *d++=*s++;
    return dst;
}
void *memset(void *dst,int v,size_t n) {
    unsigned char *d=dst;
    while(n--) *d++=v;
    return dst;
}
int strcmp(const char *a,const char *b) {
    while(*a && *a==*b) {a++;b++;}
    return (unsigned char)*a-(unsigned char)*b;
}
void *malloc(size_t n) {
    if(n>HEAP_END-S.used) return NULL;
    void *ptr=arena.bytes+S.used;
    S.used=(S.used+n+15)&~(size_t)15;
    return ptr;
}
void free(void *p) { (void)p; } /* One compression operation per arena. */
static void send_all(int fd,const unsigned char *p,size_t n) {
    while(n) {
        long k=write_fd(fd,p,n);
        if(k<=0) quit(81);
        p+=k;
        n-=k;
    }
}
int prepare(unsigned long flags) {
    if(flags>3) quit(82);
    last=flags&2;
    if(!(flags&1)) {
        memcpy(S.magic,"THESEUS1",8);
        S.used=4096;
        return 0;
    }
    size_t done=0;
    while(done<SIZE) {
        long n=read_fd(3,arena.bytes+done,SIZE-done);
        if(n<=0) quit(83);
        done+=n;
    }
    for(int i=0;i<8;i++) if(S.magic[i]!="THESEUS1"[i]) quit(84);
    uintptr_t base=(uintptr_t)arena.bytes;
    if(S.used<4096 || S.used>HEAP_END || S.sp<base+HEAP_END ||
       S.sp>base+SIZE-8 || S.sp%16!=8 || S.eof) quit(85);
    return 1;
}
_Noreturn void publish(void) {
    S.generation++;
    send_all(4,arena.bytes,SIZE);
    quit(75);
}
size_t fread(void *buf,size_t size,size_t count,FILE *stream) {
    if(stream!=stdin || size!=1) quit(86);
    size_t done=0;
    while(done<count) {
        long n=read_fd(0,(unsigned char *)buf+done,count-done);
        if(n<0) quit(87);
        if(!n) {
            if(last) { S.eof=1; break; }
            suspend_read();
            continue;
        }
        done+=n;
        S.consumed+=n;
    }
    return done;
}
int feof(FILE *f){return f==stdin && S.eof;}
int ferror(FILE *f){(void)f;return 0;}
size_t fwrite(const void *buf,size_t size,size_t count,FILE *stream) {
    if(stream!=stdout || size!=1) quit(88);
    send_all(1,buf,count);
    S.emitted+=count;
    return count;
}
int fputs(const char *s,FILE *f){(void)s;(void)f;quit(89);}
void __assert_fail(const char *a,const char *b,unsigned c,const char *d){
    (void)a;(void)b;(void)c;(void)d;quit(90);
}
