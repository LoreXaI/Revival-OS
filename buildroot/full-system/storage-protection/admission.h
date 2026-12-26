#ifndef REVIVAL_STORAGE_ADMISSION_H
#define REVIVAL_STORAGE_ADMISSION_H
/* In-process only. Never persist an authorization across exec or boot. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define REVIVAL_GATE_DIR "/run/revival-storage-protection/"
struct revival_ticket { char proof[256]; };

static inline int revival_quiet(void)
{
    struct stat s;
    return !lstat("/run/revival-storage-protection",&s) && S_ISDIR(s.st_mode) &&
           s.st_uid==0 && s.st_gid==0 && !(s.st_mode&0022) &&
           lstat(REVIVAL_GATE_DIR "pending",&s)<0 && errno==ENOENT &&
           lstat(REVIVAL_GATE_DIR "overflow",&s)<0 && errno==ENOENT;
}

static inline int revival_regular(int fd, struct stat *info, char *line, size_t capacity)
{
    struct stat status;
    if (fd<0 || fstat(fd,&status) || !S_ISREG(status.st_mode) ||
        !(status.st_uid==0 && status.st_gid==0) || status.st_nlink!=1 ||
        (status.st_mode&07777)!=0644 || status.st_size<1 ||
        (unsigned long long)status.st_size>=capacity) return 0;
    ssize_t n=read(fd,line,capacity);
    if (n!=status.st_size || line[n-1]!='\n' || memchr(line,0,(size_t)n)) return 0;
    line[n]='\0';
    *info=status;
    return 1;
}

static inline int revival_still_current(const char *path, const struct stat *s)
{
    struct stat v;
    return !lstat(path,&v) && v.st_dev==s->st_dev && v.st_ino==s->st_ino &&
        v.st_nlink==1 && v.st_mode==s->st_mode && v.st_uid==s->st_uid &&
        v.st_gid==s->st_gid && v.st_size==s->st_size;
}

/* Signed 64-bit positive domain. Reject overflow before multiplying. */
static inline int revival_decision(const char *text, const char *gate, const struct stat *gs)
{
    if (strncmp(text,"v1 ",3)) return 0;
    text+=3;
    long long v[13]={0};
    for (unsigned i=0;i<13;i++) {
        const char *begin=text;
        while (*text>='0' && *text<='9') {
            int n=*text++-'0';
            if (v[i]>(LLONG_MAX-n)/10) return 0;
            v[i]=v[i]*10+n;
        }
        if (text==begin || (text-begin>1 && *begin=='0') ||
            *text++!=(i==12 ? '\n' : ' ')) return 0;
    }
    if (*text || !v[0] || !v[1] || v[1]!=(long long)gs->st_ino || v[2]>999999999999LL)
        return 0;
    for (unsigned i=3;i<8;i++)
        if (v[i]>1 || (v[i] ? v[i+5]!=v[0] : v[i+5]>=v[0])) return 0;
    char expected[96];
    int n=snprintf(expected,sizeof(expected),"v1 %lld %lld %lld %lld %lld %lld\n",
                   v[2],v[3],v[4],v[5],v[6],v[7]);
    struct timespec uptime;
    return n>0 && (size_t)n<sizeof(expected) && !strcmp(gate,expected) &&
        clock_gettime(CLOCK_BOOTTIME,&uptime)==0 && v[2]<=uptime.tv_sec &&
        uptime.tv_sec-v[2]<=330 && !v[3] && !v[6] && !v[7];
}

/* Both descriptors stay open through validation, so an unlinked inode
 * cannot be recycled into the same sample. Writers use rename only. This
 * checks a snapshot, not the subsequent execution of a remote RPC. */
static inline int revival_permit(struct revival_ticket *ticket)
{
    const int flags=O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK;
    struct stat proof, gate;
    char line[96];
    ticket->proof[0]=0;
    if (!revival_quiet()) return 0;
    int a=open(REVIVAL_GATE_DIR "gate-proof",flags);
    if (a<0) return 0;
    int b=open(REVIVAL_GATE_DIR "gate",flags);
    int ok=revival_regular(a,&proof,ticket->proof,sizeof(ticket->proof)) &&
           revival_regular(b,&gate,line,sizeof(line)) &&
           revival_decision(ticket->proof,line,&gate) &&
           revival_quiet() &&
           revival_still_current(REVIVAL_GATE_DIR "gate",&gate) &&
           revival_still_current(REVIVAL_GATE_DIR "gate-proof",&proof) &&
           revival_quiet();
    if (b>=0 && close(b)) ok=0;
    if (close(a)) ok=0;
    if (!ok) ticket->proof[0]=0;
    return ok;
}

static inline int revival_revalidate(const struct revival_ticket *original)
{
    struct revival_ticket now;
    return original->proof[0] && revival_permit(&now) && !strcmp(original->proof,now.proof);
}

static inline int revival_acquisition_blocked(void)
{
    struct revival_ticket t;
    return !revival_permit(&t);
}
#endif
