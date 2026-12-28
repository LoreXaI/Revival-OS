/* SPDX-License-Identifier: GPL-3.0-or-later */
/*
 * PHY-01. Read-only subset of MEM-04 storage.c (scan, file 1, epoch 0).
 * A trusted custodian supplies an independent open file description on fd 3.
 * Does not create, discover, open, modify or evict any file. One report on pipe 1.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error The synthetic fixture uses little endian uint32 words.
#endif
enum { FD=3, M=1<<20, B=M/8, DOSE=128, BYTES=DOSE*M, PAGE=4096, PAGES=BYTES/PAGE };
typedef int64_t ns;
static uint32_t expected[B/4], got[B/4];
static unsigned char vec[PAGES];
static ns dt[DOSE];

static int number(const char *s, uintmax_t *v) {
    if (!*s || *s=='0' || strspn(s,"0123456789")!=strlen(s)) return 0;
    errno=0;
    *v=strtoumax(s,NULL,10);
    return !errno;
}

static ns stamp(clockid_t id) {
    struct timespec t;
    if (clock_gettime(id,&t)) return -1;
    return (ns)t.tv_sec*1000000000 + t.tv_nsec;
}

static int pages(void) {
    void *p=mmap(NULL,BYTES,PROT_NONE,MAP_SHARED,FD,0);
    if (p==MAP_FAILED) return -1;
    int rc=mincore(p,BYTES,vec);
    int status=errno;
    if (munmap(p,BYTES)) return -1;
    if (rc) { errno=status; return -1; }
    int n=0;
    for (unsigned i=0;i<PAGES;i++) n+=vec[i]&1;
    return n;
}

static int same(const struct stat *a, const struct stat *b) {
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino &&
        a->st_mode==b->st_mode && a->st_nlink==b->st_nlink &&
        a->st_uid==b->st_uid && a->st_gid==b->st_gid &&
        a->st_size==b->st_size && a->st_blocks==b->st_blocks &&
        a->st_atim.tv_sec==b->st_atim.tv_sec && a->st_atim.tv_nsec==b->st_atim.tv_nsec &&
        a->st_mtim.tv_sec==b->st_mtim.tv_sec && a->st_mtim.tv_nsec==b->st_mtim.tv_nsec &&
        a->st_ctim.tv_sec==b->st_ctim.tv_sec && a->st_ctim.tv_nsec==b->st_ctim.tv_nsec;
}

#define FAIL(tag,err) do { stage=(tag); reason=(err); goto done; } while (0)
#define TIMESTAMP(var,id) do { (var)=stamp(id); if ((var)<0) FAIL("clock",errno); } while (0)
int main(int argc, char **argv) {
    struct stat stream, before, after;
    if (fstat(STDOUT_FILENO,&stream) || !S_ISFIFO(stream.st_mode)) return 3;
    const char *stage="args";
    int reason=0, pre=-1, post=-1;
    uintmax_t device, inode;
    char arm='?';
    int cold=0;
    unsigned verified=0;
    ns cpu=0, t=0, start=0, last=0, elapsed_cpu=0, closed=0;
    if (argc!=5 || (strcmp(argv[1],"N") && strcmp(argv[1],"S")) ||
        (strcmp(argv[2],"cold") && strcmp(argv[2],"warm")) ||
        !number(argv[3],&device) || !number(argv[4],&inode)) goto done;
    arm=argv[1][0];
    cold=!strcmp(argv[2],"cold");
    if (getpid()==1 || sysconf(_SC_PAGESIZE)!=PAGE) FAIL("platform",0);
    int flags=fcntl(FD,F_GETFL);
    if (flags<0) FAIL("descriptor",errno);
    if ((flags&O_ACCMODE)!=O_RDONLY || !(flags&O_NOATIME) || !(flags&O_NOFOLLOW) ||
        (flags&(O_DIRECT|O_PATH|O_NONBLOCK|O_ASYNC|O_APPEND))) FAIL("flags",0);
    if (fstat(FD,&before)) FAIL("stat",errno);
    if (before.st_dev!=device || before.st_ino!=inode) FAIL("identity",0);
    if (!S_ISREG(before.st_mode) || before.st_nlink!=1 || before.st_uid!=geteuid() ||
        ((before.st_mode & 07777)!=0600 && (before.st_mode & 07777)!=0400) ||
        before.st_size!=BYTES || before.st_blocks<BYTES/512) FAIL("fixture",0);
    if (lseek(FD,0,SEEK_CUR)!=0) FAIL("offset",0);
    for (unsigned i=0;i<B/4;i++) expected[i]=(i*2654435761u)^0xa5a5a5a5u;
    if ((pre=pages())<0) FAIL("mincore-before",errno);
    if (pre!=(cold?0:PAGES)) FAIL("cache",0);
    TIMESTAMP(cpu,CLOCK_PROCESS_CPUTIME_ID);
    TIMESTAMP(start,CLOCK_MONOTONIC);
    t=start;
    if (arm=='S') {
        int e=posix_fadvise(FD,0,0,POSIX_FADV_SEQUENTIAL);
        if (e) FAIL("advice",e);
    }
    for (unsigned i=0;i<DOSE;i++) {
        for (unsigned j=0;j<M/B;j++) {
            expected[0]=1;
            expected[1]=i*(M/B)+j;
            expected[2]=0;
            ssize_t n=read(FD,got,B);
            if (n!=B) FAIL("read",n<0?errno:0);
            if (memcmp(got,expected,B)) FAIL("content",0);
            verified+=B;
        }
        TIMESTAMP(last,CLOCK_MONOTONIC);
        if (last<=t) FAIL("interval",0);
        dt[i]=last-t;
        t=last;
    }
    TIMESTAMP(elapsed_cpu,CLOCK_PROCESS_CPUTIME_ID);
    elapsed_cpu-=cpu;
    if (elapsed_cpu<=0 || lseek(FD,0,SEEK_CUR)!=BYTES) FAIL("accounting",0);
    if ((post=pages())<0) FAIL("mincore-after",errno);
    if (fstat(FD,&after)) FAIL("restat",errno);
    if (!same(&before,&after)) FAIL("changed",0);
    stage=NULL;
done: ;
    int rc_close;
    rc_close=close(FD);
    if (rc_close && !stage) {stage="close"; reason=errno;}
    closed=stamp(CLOCK_MONOTONIC);
    if (!stage && closed<last) {stage="clock-end"; reason=0;}
    /* Keep a single record within Linux PIPE_BUF. Never output on the timed path. */
    char line[4096];
    size_t used=0;
#define ADD(...) do { \
    int k=snprintf(line+used,sizeof(line)-used,__VA_ARGS__); \
    if (k<0 || (size_t)k>=sizeof(line)-used) return 3; \
    used+=(size_t)k; \
} while(0)
    ADD("{\"schema\":\"phy01-read-v1\",\"arm\":\"%c\",\"verified_B\":%u,"
        "\"pre_pages\":%d,\"post_pages\":%d,",arm,verified,pre,post);
    if (stage) {
        ADD("\"close_rc\":%d,",rc_close);
        ADD("\"ok\":false,\"stage\":\"%s\",\"errno\":%d}\n",stage,reason);
    } else {
        ADD("\"ok\":true,\"start_ns\":%"PRId64",\"last_ns\":%"PRId64","
            "\"closed_ns\":%"PRId64",\"cpu_ns\":%"PRId64",\"step_ns\":[",
            start,last,closed,elapsed_cpu);
        for (unsigned i=0;i<DOSE;i++) ADD("%s%"PRId64,i?",":"",dt[i]);
        ADD("]}\n");
    }
    if (write(STDOUT_FILENO,line,used)!=(ssize_t)used) return 3;
    return stage?2:0;
}
