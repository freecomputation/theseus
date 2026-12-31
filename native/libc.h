/* The small subset of the C library used by the standalone Linux filter. */
#ifndef LINUX_FILTER_H
#define LINUX_FILTER_H
#include <stddef.h>
#define CHAR_BIT __CHAR_BIT__
#define INT_MAX __INT_MAX__
#define UINT_MAX (2u * __INT_MAX__ + 1u)
#define ULONG_MAX (2ul * __LONG_MAX__ + 1ul)
typedef long off_t;
typedef struct { int fd, eof, error; } FILE;
extern FILE *stdin, *stdout, *stderr;
size_t fread(void *, size_t, size_t, FILE *);
size_t fwrite(const void *, size_t, size_t, FILE *);
int feof(FILE *);
int ferror(FILE *);
int fputs(const char *, FILE *);
void *malloc(size_t);
void *calloc(size_t,size_t);
void free(void *);
void *memcpy(void *, const void *, size_t);
void *memset(void *, int, size_t);
int memcmp(const void *, const void *, size_t);
int strcmp(const char *, const char *);
_Noreturn void _exit(int);
#define assert(test) ((test) ? (void)0 : _exit(125))
#endif
