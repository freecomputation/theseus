/* Single-use static Linux filter. No checkpoint, event or migration API. */
#include "libc.h"

static FILE files[] = {{0,0,0}, {1,0,0}, {2,0,0}};
FILE *stdin=files, *stdout=files+1, *stderr=files+2;

static int syscall3(int nr, int fd, const void *p, unsigned count) {
    int rc;
    __asm__ volatile("int $0x80" : "=a"(rc)
                     : "a"(nr), "b"(fd), "c"(p), "d"(count) : "memory","cc");
    return rc;
}
_Noreturn void _exit(int rc) {
    syscall3(1,rc,NULL,0);
    __builtin_unreachable();
}
static size_t transfer(int nr, FILE *f, const unsigned char *p, size_t n) {
    size_t done=0;
    while(done<n) {
        int k=syscall3(nr,f->fd,p+done,n-done);
        if(k==-4) continue; /* EINTR */
        if(k<0 || (k==0 && nr==4)) { f->error=1; break; }
        if(!k) { f->eof=1; break; }
        done+=k;
    }
    return done;
}
size_t fread(void *p,size_t size,size_t n,FILE *f) {
    assert(size==1);
    return transfer(3,f,p,n);
}
size_t fwrite(const void *p,size_t size,size_t n,FILE *f) {
    assert(size==1);
    return transfer(4,f,p,n);
}
int feof(FILE *f) { return f->eof; }
int ferror(FILE *f) { return f->error; }
int fputs(const char *s,FILE *f) {
    size_t n=0;
    while(s[n]) n++;
    return fwrite(s,1,n,f)==n ? 0 : -1;
}

/* A filter invocation owns a single arena for the lifetime of the process. */
static unsigned char heap[384*1024] __attribute__((aligned(16)));
static size_t used;
void *malloc(size_t n) {
    if(n>sizeof(heap)-used) return NULL;
    void *p=heap+used;
    used+=(n+15)&~15u;
    return p;
}
void free(void *p) { (void)p; }
void *memcpy(void *dst,const void *src,size_t n) {
    unsigned char *d=dst;
    const unsigned char *s=src;
    while(n--) *d++=*s++;
    return dst;
}
void *memset(void *dst,int c,size_t n) {
    unsigned char *d=dst;
    while(n--) *d++=c;
    return dst;
}
int memcmp(const void *a,const void *b,size_t n) {
    const unsigned char *p=a,*q=b;
    while(n--) {
        int delta=*p++ - *q++;
        if(delta) return delta;
    }
    return 0;
}
int strcmp(const char *a,const char *b) {
    while(*a && *a==*b) { a++; b++; }
    return (unsigned char)*a-(unsigned char)*b;
}
