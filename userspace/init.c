// Two different PID 1 programs for a disposable amd64 Linux guest.
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

enum { stream = 8, handoff = 9, size = 136 };
struct record {
    dev_t root;
    ino_t socket;
    pid_t worker;
    char boot[37];
};
static void fail(const char *test, int line) {
    printf("roots-error line=%d test=%s errno=%d\n", line, test, errno);
    for (;;) pause();
}
#define check(x) do { if (!(x)) fail(#x,__LINE__); } while (0)

static void read_text(const char *path, char *buf, size_t n) {
    int fd = open(path, O_RDONLY);
    check(fd >= 0);
    ssize_t got = read(fd, buf, n-1);
    check(got > 0);
    buf[got] = 0;
    close(fd);
}

static dev_t identify(char phase, char *boot) {
    struct stat root, current, init;
    char edition[64], real[64] = {0};
    check(stat("/", &root)==0);
    check(stat("/proc/1/exe", &current)==0 && stat("/sbin/init", &init)==0);
    check(current.st_dev==root.st_dev && current.st_ino==init.st_ino);
    read_text("/proc/sys/kernel/random/boot_id", boot, 37);
    read_text("/etc/os-release", edition, sizeof edition);
    check(strcmp(edition, phase=='a' ? "ID=theseus-a\n" : "ID=theseus-b\n")==0);
    check(readlink("/bin/sh", real, sizeof(real)-1)>0);
    check(strcmp(real, phase=='a' ? "busybox" : "dash")==0);
    printf("root %c pid=%d dev=%lu init=%lu shell=%s boot=%s\n",
           phase,getpid(),(unsigned long)root.st_dev,(unsigned long)init.st_ino,real,boot);
    pid_t child = fork();
    check(child >= 0);
    if (child==0) {
        execl("/bin/sh","sh","-c","exec /bin/uname -sr",(char*)NULL);
        _exit(1);
    }
    int status;
    check(waitpid(child,&status,0)==child && status==0);
    return root.st_dev;
}

static ino_t connection(void) {
    struct stat info;
    struct tcp_info tcp;
    socklen_t n=sizeof tcp;
    check(fstat(stream,&info)==0 && S_ISSOCK(info.st_mode));
    check(getsockopt(stream,IPPROTO_TCP,TCP_INFO,&tcp,&n)==0);
    check(tcp.tcpi_state==TCP_ESTABLISHED);
    int pending;
    check(ioctl(stream,FIONREAD,&pending)==0 && pending==size);
    printf("established inode=%lu queued=%d\n",(unsigned long)info.st_ino,pending);
    return info.st_ino;
}

static void request(unsigned char n) {
    check(send(stream,&n,1,MSG_NOSIGNAL)==1);
}

static void report(int n) {
    unsigned char data[size];
    check(recv(stream,data,size,MSG_WAITALL)==size);
    printf("record %d ",n);
    for (int i=0;i<size;i++) printf("%02x",data[i]);
    puts("");
}

#ifdef PHASE_a
static void first(void) {
    struct record r = {0};
    r.root = identify('a',r.boot);
    int fd = socket(AF_INET,SOCK_STREAM,0);
    struct sockaddr_in addr = {.sin_family=AF_INET, .sin_port=htons(9090),
                               .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    check(fd>=0 && bind(fd,(void*)&addr,sizeof addr)==0 && listen(fd,1)==0);
    r.worker = fork();
    check(r.worker>=0);
    if (!r.worker) {
        close(fd);
        execl("/run/worker","worker",(char*)NULL);
        _exit(1);
    }
    int peer = accept(fd,NULL,NULL);
    check(peer>=0 && dup2(peer,stream)==stream);
    if (peer!=stream) close(peer);
    close(fd);  // there is no listener for a reconnect
    for (int n=1;n<=2;n++) { request(n); report(n); }
    // Only poll for readiness. No byte of record 3 enters this program.
    int threshold = size;
    check(setsockopt(stream,SOL_SOCKET,SO_RCVLOWAT,&threshold,sizeof threshold)==0);
    request(3);
    struct pollfd watch = { .fd=stream, .events=POLLIN };
    check(poll(&watch,1,30000)==1 && (watch.revents&POLLIN));
    r.socket = connection();
    int p[2];
    check(pipe(p)==0 && write(p[1],&r,sizeof r)==sizeof r);
    close(p[1]);
    check(dup2(p[0],handoff)==handoff);
    if (p[0]!=handoff) close(p[0]);
    check(mount(NULL,"/",NULL,MS_REC|MS_PRIVATE,NULL)==0);
    check(mount("/dev","/next/dev",NULL,MS_MOVE,NULL)==0);
    check(mount("/proc","/next/proc",NULL,MS_MOVE,NULL)==0);
    check(mount("/run","/next/run",NULL,MS_MOVE,NULL)==0);
    check(chdir("/next")==0);
    check(syscall(SYS_pivot_root,".","retired")==0);
    check(chdir("/")==0);
    execl("/sbin/init","/sbin/init",(char*)NULL);
    fail("exec successor",__LINE__);
}
#else
static void second(void) {
    struct record r;
    check(read(handoff,&r,sizeof r)==sizeof r);
    close(handoff);
    check(umount("/retired")==0 && rmdir("/retired")==0);
    check(access("/bin/busybox",F_OK)<0 && errno==ENOENT);
    char boot[37];
    check(identify('b',boot)!=r.root && !strcmp(r.boot,boot));
    check(connection()==r.socket);
    report(3);
    for (int n=4;n<=6;n++) { request(n); report(n); }
    close(stream);
    int status;
    check(waitpid(r.worker,&status,0)==r.worker && status==0);
    printf("roots-pass worker=%d retired=unmounted\n",r.worker);
    for (;;) pause();
}
#endif
int main(void) {
    setvbuf(stdout,NULL,_IONBF,0);
    if (getpid()!=1 || !getenv("THESEUS_LAB") || strcmp(getenv("THESEUS_LAB"),"roots")) return 1;
    char cmd[1024];
    read_text("/proc/cmdline",cmd,sizeof cmd);
    check(strstr(cmd," theseus.disposable=1 ")!=NULL);
#ifdef PHASE_a
    first();
#else
    second();
#endif
    return 1;
}
