// SPDX-License-Identifier: GPL-3.0-or-later
// Private offline prototype. Loader supplies protected dirfd and attested static ELF.
// One control byte at a time. No path arguments. No fallback to a named file.
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <linux/magic.h>
enum { DIRFD=3, ELF=4, M=1<<20, B=M/8, SIZE=128*M };
static uint32_t buf[B/4];
static struct stat root, elf, anchor;
static int held=-1;

#define CHECK(x) do { if(!(x)) fail(__LINE__); } while(0)
static int close_one(int *fd) {
    int value=*fd;
    *fd=-1;
    return value<0 ? 0 : close(value);
}
static void fail(int line) {
    int e=errno;
    int rc=close_one(&held);
    dprintf(1,"VETO %d %d %d\n",line,e,rc);
    _exit(2);
}
static int same(int fd, const struct stat *a) {
    struct stat s;
    return !fstat(fd,&s) && a->st_ino==s.st_ino && a->st_dev==s.st_dev &&
           a->st_mode==s.st_mode && a->st_uid==s.st_uid && a->st_gid==s.st_gid &&
           a->st_nlink==s.st_nlink && a->st_size==s.st_size && a->st_blocks==s.st_blocks &&
           a->st_ctim.tv_sec==s.st_ctim.tv_sec && a->st_ctim.tv_nsec==s.st_ctim.tv_nsec &&
           a->st_mtim.tv_sec==s.st_mtim.tv_sec && a->st_mtim.tv_nsec==s.st_mtim.tv_nsec &&
           a->st_atim.tv_sec==s.st_atim.tv_sec && a->st_atim.tv_nsec==s.st_atim.tv_nsec;
}
static void pin(char *s,uintmax_t n) {
    char text[32]; snprintf(text,sizeof(text),"%ju",n);
    CHECK(n && !strcmp(s,text));
}
static uint64_t stamp(void) {
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void emit(const char *s) {
    size_t n=strlen(s);
    CHECK(n<=4096 && write(1,s,n)==(ssize_t)n);
}
static void command(char expected) {
    struct pollfd p={.fd=0,.events=POLLIN};
    char c=0;
    CHECK(poll(&p,1,30000)==1 && p.revents==POLLIN && read(0,&c,1)==1 && c==expected);
}
static int reopen(int original) {
    char path[64];
    snprintf(path,sizeof(path),"/proc/self/fd/%d",original);
    struct statfs fs;
    CHECK(!statfs("/proc/self/fd",&fs) && fs.f_type==PROC_SUPER_MAGIC);
    int fd=open(path,O_RDONLY|O_NOATIME|O_CLOEXEC);
    int fl=fcntl(fd,F_GETFL);
    CHECK(fl>=0 && !(fl & O_ACCMODE) && (fl&O_NOATIME) && same(fd,&anchor));
    CHECK(lseek(fd,0,SEEK_CUR)==0 && lseek(original,0,SEEK_CUR)!=0);
    return fd;
}
static void edges(void) {
    CHECK(same(held,&anchor) && same(ELF,&elf) && same(DIRFD,&root));
    CHECK(lseek(held,0,SEEK_CUR)==1);
}
static void prepare(void) {
    struct statfs fs;
    CHECK(!fstatfs(DIRFD,&fs) && fs.f_type==EXT4_SUPER_MAGIC && fs.f_bsize==4096 &&
          fs.f_bavail>SIZE/4096+16384 && fs.f_ffree>8);
    int writer=openat(DIRFD,".",O_TMPFILE|O_EXCL|O_RDWR|O_CLOEXEC|O_NOATIME,0600);
    CHECK(writer>=5);
    held=writer;
    CHECK(!fstat(writer,&anchor) && S_ISREG(anchor.st_mode) && anchor.st_nlink==0 &&
          anchor.st_dev==root.st_dev && anchor.st_uid==geteuid() && (anchor.st_mode&07777)==0600 &&
          anchor.st_size==0);
    for(unsigned i=0;i<B/4;i++) buf[i]=(i*2654435761u)^0xa5a5a5a5u;
    for(unsigned i=0;i<SIZE/B;i++) {
        struct pollfd in={.fd=0,.events=POLLIN};
        if(!(i%16)) CHECK(poll(&in,1,0)==0);
        buf[0]=1; buf[1]=i; buf[2]=0;
        CHECK(write(writer,buf,B)==B);
    }
    CHECK(!fchmod(writer,0400) && !fsync(writer) && !fstat(writer,&anchor) &&
          anchor.st_size==SIZE && anchor.st_blocks>=SIZE/512 && anchor.st_nlink==0 &&
          (anchor.st_mode&07777)==0400 && lseek(writer,0,SEEK_CUR)==SIZE);
    int ro=reopen(writer);
    CHECK(!close_one(&held));
    held=ro;
    CHECK(lseek(held,1,SEEK_SET)==1);
    edges();
}
static volatile sig_atomic_t timed;
static void deadline(int sig) { (void)sig; timed=1; }
static void measure(unsigned idx,char arm,const char *cache) {
    edges();
    if(!strcmp(cache,"cold")) CHECK(!posix_fadvise(held,0,SIZE,POSIX_FADV_DONTNEED));
    int p[2];
    CHECK(!pipe2(p,O_CLOEXEC));
    uint64_t start=stamp();
    int fd=reopen(held);
    char dev[32],ino[32],sel[]={arm,0};
    snprintf(dev,sizeof(dev),"%ju",(uintmax_t)anchor.st_dev);
    snprintf(ino,sizeof(ino),"%ju",(uintmax_t)anchor.st_ino);
    pid_t parent=getpid(), child=fork();
    CHECK(child>=0);
    if(!child) {
        char *const args[]={"anon96",sel,(char *)cache,dev,ino,NULL};
        char *const env[]={NULL};
        if(prctl(PR_SET_PDEATHSIG,SIGKILL) || getppid()!=parent ||
           dup2(p[1],1)!=1 || dup2(fd,3)!=3 || close(0) || close(2) ||
           close_range(5,~0u,0) || fcntl(ELF,F_SETFD,FD_CLOEXEC))
            _exit(100);
        fexecve(ELF,args,env);
        _exit(101);
    }
    int bad=close(fd);
    bad|=close(p[1]);
    char line[4097];
    size_t n=0;
    alarm(45);
    while(!bad && !timed) {
        struct pollfd ps[2]={{.fd=0,.events=POLLIN},{.fd=p[0],.events=POLLIN}};
        if(poll(ps,2,45000)<=0 || ps[0].revents) { bad=1; break; }
        ssize_t got=read(p[0],line+n,sizeof(line)-n);
        if(got<0) { bad=1; break; }
        if(!got) break;
        n+=got;
        if(n==sizeof(line)) bad=1;
    }
    bad|=close(p[0]);
    if(bad || timed) kill(child,SIGKILL);
    int status=0;
    pid_t done;
    while((done=waitpid(child,&status,0))<0 && errno==EINTR) kill(child,SIGKILL);
    alarm(0);
    CHECK(done==child && !bad && !timed && WIFEXITED(status));
    edges();
    CHECK(n>1 && line[n-1]=='\n' && !memchr(line,'\n',n-1) && !memchr(line,0,n));
    line[n]=0;
    char header[160];
    snprintf(header,sizeof(header),"ROW %u %c %"PRIu64" %"PRIu64" %d\n",
             idx,arm,start,stamp(),WEXITSTATUS(status));
    emit(header);
    emit(line);
    CHECK(!WEXITSTATUS(status));
}
int main(int argc,char **argv) {
    if(getpid()==1 || argc!=6 || (strcmp(argv[1],"cold") && strcmp(argv[1],"warm"))) return 3;
    struct stat in,out;
    struct sigaction sa={.sa_handler=deadline};
    umask(077);
    CHECK(signal(SIGPIPE,SIG_IGN)!=SIG_ERR && !sigaction(SIGALRM,&sa,NULL));
    CHECK(!close_range(5,~0u,0));
    CHECK(!fstat(0,&in) && S_ISFIFO(in.st_mode) && !fstat(1,&out) && S_ISFIFO(out.st_mode));
    CHECK(!fstat(DIRFD,&root) && S_ISDIR(root.st_mode) && (root.st_mode&07777)==0700 &&
          root.st_uid==geteuid() && (fcntl(DIRFD,F_GETFL)&(O_DIRECTORY|O_NOFOLLOW))==(O_DIRECTORY|O_NOFOLLOW));
    CHECK(!fstat(ELF,&elf) && S_ISREG(elf.st_mode) && elf.st_nlink==1 && elf.st_uid==geteuid() &&
          (elf.st_mode&07777)==0500 && (fcntl(ELF,F_GETFL)&(O_ACCMODE|O_NOFOLLOW|O_PATH))==O_NOFOLLOW);
    pin(argv[2],root.st_dev); pin(argv[3],root.st_ino); pin(argv[4],elf.st_dev); pin(argv[5],elf.st_ino);
    command('C');
    prepare();
    char line[160];
    snprintf(line,sizeof(line),"READY %ju %ju %jd %ju\n",(uintmax_t)anchor.st_dev,
             (uintmax_t)anchor.st_ino,(intmax_t)anchor.st_size,(uintmax_t)anchor.st_blocks);
    emit(line);
    for(unsigned i=0;i<6;i++) {
        char arm="NNNSSN"[i];
        command(arm);
        measure(i,arm,argv[1]);
    }
    command('R');
    edges();
    CHECK(!close_one(&held) && !close(3) && !close(4));
    emit("RELEASED\n");
    return 0;
}
