/* MEM-03 B. One resident closed-loop reader and one X0D v3-count writer.
 * No disk, network, scheduling changes, or arguments naming target files.
 * All output after the work. --selftest does not open the probe.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define POINT "/proc/xor_lab_v3_count"
#define WORDS (128u * 1024u / 4u)
#define SLOTS 64u
#define STAMPS 65536u
#define MS 1000000ULL
#define NS 1000000000ULL
#define WATCH (15 * NS)
#include "commands.h"

static _Alignas(64) uint32_t image[SLOTS][WORDS], page[WORDS];
static uint64_t stamp[STAMPS];
static volatile sig_atomic_t finished;
struct info {
    char before[8192], after[8192], outcome[2048];
    uint64_t issue, stopped, start_sample, end_sample;
    int wr, err;
};
static struct info *state;
static void noted(int sig) { (void)sig; finished = 1; }
static uint64_t ns(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock,&t)) _exit(80);
    return (uint64_t)t.tv_sec*NS+(uint64_t)t.tv_nsec;
}
static uint64_t now(void) { return ns(CLOCK_MONOTONIC); }
static uint32_t reference(unsigned n, unsigned k) {
    return ((n+3u)*UINT32_C(0x9e3779b9)) ^ ((k+1u)*UINT32_C(0x7f4a7c15));
}
static int one(unsigned i) {
    unsigned n=i&(SLOTS-1);
    memcpy(page,image[n],sizeof(page));
    for (unsigned k=0;k<WORDS;k++) {
        if (page[k]!=reference(n,k)) return -1;
    }
    return 0;
}
static int capture(char *buf,size_t cap,size_t *pos,const char *name) {
    int fd=open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) return -1;
    ssize_t got;
    size_t orig=*pos;
    do {
        if (*pos+1>=cap) { close(fd); return -1; }
        got=read(fd,buf+*pos,cap-*pos-1);
        if (got>0) *pos+=(size_t)got;
    } while (got>0);
    buf[*pos]=0;
    if (close(fd) || got<0 || orig==*pos || buf[*pos-1]!='\n') return -1;
    return 0;
}
static int outer(char *buf,size_t cap) {
    size_t pos=0;
    return capture(buf,cap,&pos,"/proc/uptime") ||
           capture(buf,cap,&pos,"/proc/stat") ||
           capture(buf,cap,&pos,"/proc/interrupts") ||
           capture(buf,cap,&pos,"/proc/uptime");
}
static int pause_ms(unsigned ms) {
    const struct timespec t={ms/1000,(ms%1000)*1000000L};
    return nanosleep(&t,NULL);
}
static int writer(int start,pid_t parent,const char *cmd) {
    char b;
    if (prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid()!=parent ||
        read(start,&b,1)!=1 || b!='R' || close(start)) return 61;
    if (pause_ms(220)) return 62;
    if (!cmd) {
        state->issue=now();
        if (pause_ms(80)) return 63;
        state->stopped=now();
        return 0;
    }
    int fd=open(POINT,O_WRONLY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) return 64;
    state->start_sample=now();
    if (outer(state->before,sizeof(state->before))) return 65;
    state->issue=now();
    state->wr=write(fd,cmd,strlen(cmd));
    state->err=(state->wr<0)?errno:0;
    state->stopped=now();
    int rc=close(fd);
    if (outer(state->after,sizeof(state->after))) return 66;
    state->end_sample=now();
    size_t pos=0;
    if (capture(state->outcome,sizeof(state->outcome),&pos,POINT)) return 67;
    return rc || state->wr!=(int)strlen(cmd) ? 68:0;
}
static int same_cpu(void) {
    cpu_set_t s;
    CPU_ZERO(&s);
    return sched_getaffinity(0,sizeof(s),&s)==0 && CPU_COUNT(&s)==1 &&
        CPU_ISSET(0,&s) && sched_getscheduler(0)==SCHED_OTHER && getpriority(PRIO_PROCESS,0)==0;
}
int main(int argc,char **argv) {
    if (argc!=2) return 2;
    int smoke=!strcmp(argv[1],"--selftest");
    const char *cmd=NULL;
    if (!smoke) {
        for (size_t j=0;j<sizeof(cases)/sizeof(cases[0]);j++)
            if (!strcmp(cases[j].id,argv[1])) cmd=cases[j].command;
        if (!cmd || geteuid()!=0 || !same_cpu()) return 3;
    }
    state=mmap(NULL,sizeof(*state),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if (state==MAP_FAILED) return 4;
    memset(state,0,sizeof(*state));
    for (unsigned n=0;n<SLOTS;n++) for (unsigned k=0;k<WORDS;k++) image[n][k]=reference(n,k);
    for (unsigned n=0;n<SLOTS;n++) if (one(n)) return 5;
    for (unsigned i=0;i<STAMPS;i+=128) stamp[i]=now();
    struct sigaction action={.sa_handler=noted,.sa_flags=SA_NOCLDSTOP};
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGCHLD,&action,NULL)) return 6;
    int go[2];
    if (pipe(go)) return 7;
    const pid_t parent=getpid();
    pid_t pid=fork();
    if (pid<0) return 8;
    if (!pid) {
        close(go[1]);
        _exit(writer(go[0],parent,cmd));
    }
    close(go[0]);
    /* Break copy-on-write before the reader is released. */
    for (unsigned i=0;i<STAMPS;i+=128) stamp[i]=now();
    if (one(0)) return 9;
    struct rusage first,last;
    if (getrusage(RUSAGE_SELF,&first)) return 10;
    uint64_t begin_cpu=ns(CLOCK_PROCESS_CPUTIME_ID),begin=now(),t=begin,done=0;
    if (write(go[1],"R",1)!=1 || close(go[1])) return 11;
    unsigned n=0;
    uint64_t stop=begin+(smoke?550:2200)*MS;
    int error=0,status=0;
    while (t<stop || !done) {
        if (n==STAMPS || t-begin>WATCH) { error=12; break; }
        if (one(n)) { error=13; break; }
        stamp[n++]=t=now();
        if (finished && !done) {
            done=t;
            if (done+250*MS>stop) stop=done+250*MS;
        }
    }
    uint64_t end_cpu=ns(CLOCK_PROCESS_CPUTIME_ID);
    if (getrusage(RUSAGE_SELF,&last)) error=14;
    if (waitpid(pid,&status,0)!=pid) return 15;
    if (!WIFEXITED(status) || WEXITSTATUS(status)) error=16;
    if (!smoke) {
        fputs(state->before,stdout);
        fputs(state->after,stdout);
        fputs(state->outcome,stdout);
        printf("@exit %d\n",error);
    }
    printf("{\"event\":\"mem03-reader-v1\",\"kind\":\"%s\",\"code\":%d,\"status\":%d,"
           "\"write_rc\":%d,\"write_errno\":%d,\"sample_start_ns\":%"PRIu64",\"sample_end_ns\":%"PRIu64","
           "\"issue_ns\":%"PRIu64",\"stopped_ns\":%"PRIu64",\"child_observed_ns\":%"PRIu64","
           "\"begin_ns\":%"PRIu64",\"end_ns\":%"PRIu64",\"reader_cpu_ns\":%"PRIu64","
           "\"minflt\":%ld,\"majflt\":%ld,\"nvcsw\":%ld,\"nivcsw\":%ld,"
           "\"units\":%u,\"request_B\":%zu,\"resident_B\":%zu,\"verified\":%s,\"completed_ns\":[",
           smoke?"selftest":"physical",error,status,state->wr,state->err,state->start_sample,state->end_sample,
           state->issue,state->stopped,done,begin,t,end_cpu-begin_cpu,last.ru_minflt-first.ru_minflt,
           last.ru_majflt-first.ru_majflt,last.ru_nvcsw-first.ru_nvcsw,last.ru_nivcsw-first.ru_nivcsw,
           n,sizeof(page),sizeof(image),error?"false":"true");
    for (unsigned i=0;i<n;i++) printf("%s%"PRIu64,i?",":"",stamp[i]);
    puts("]}");
    if (fflush(stdout) || ferror(stdout)) return 17;
    return error;
}
