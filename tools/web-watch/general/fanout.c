/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Compare notification plumbing, not service cost. Harness writes one
 * invalidation at a time, waits for all three acknowledgements. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/eventfd.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <signal.h>
#include "../../../buildroot/package/revival-lan-observer/watch-fds.h"
enum { ROLES=3, ITER=64 };
#define REQUIRE(ok) do { if (!(ok)) { perror(#ok); exit(1); } } while (0)
static int ack, src[ROLES];
static long long nanos(void) {
    struct timespec t;
    REQUIRE(!clock_gettime(CLOCK_MONOTONIC,&t));
    return t.tv_sec*1000000000LL+t.tv_nsec;
}
static void notify(int fd) { REQUIRE(!eventfd_write(fd,1)); }
static void receive(int fd) {
    eventfd_t n;
    REQUIRE(!eventfd_read(fd,&n) && n==1);
}
static pid_t worker(int fd, int hub)
{
    pid_t pid=fork();
    REQUIRE(pid>=0);
    if (pid) return pid;
    struct watch_fds w;
    REQUIRE(watch_open(&w,0) && watch_add(&w,fd,1));
    notify(ack);
    for (int i=0;i<ITER;i++) {
        struct epoll_event event;
        REQUIRE(epoll_wait(w.ep,&event,1,2000)==1 && event.data.u32==1);
        receive(fd);
        if (hub) {
            for (int r=0;r<ROLES;r++) notify(src[r]);
        } else notify(ack);
    }
    watch_close(&w);
    _exit(0);
}
static long us(struct timeval v) { return 1000000L*v.tv_sec+v.tv_usec; }
int main(int argc, char **argv)
{
    REQUIRE(argc==2 && (argv[1][0]=='0' || argv[1][0]=='1'));
    int hub=argv[1][0]=='1', fan=eventfd(0,0);
    alarm(30);
    ack=eventfd(0,EFD_SEMAPHORE);
    REQUIRE(ack>=0 && fan>=0);
    for (int i=0;i<ROLES;i++) REQUIRE((src[i]=eventfd(0,0))>=0);
    pid_t p[ROLES+1];
    for (int i=0;i<ROLES;i++) p[i]=worker(src[i],0);
    if (hub) p[ROLES]=worker(fan,1);
    for (int i=0;i<ROLES+hub;i++) receive(ack);
    long long t=nanos();
    for (int i=0;i<ITER;i++) {
        if (hub) notify(fan);
        else for (int j=0;j<ROLES;j++) notify(src[j]);
        for (int j=0;j<ROLES;j++) receive(ack);
    }
    long long elapsed=nanos()-t;
    long cpu=0, switches=0, peak=0;
    for (int i=0;i<ROLES+hub;i++) {
        struct rusage ru;
        int status;
        REQUIRE(wait4(p[i],&status,0,&ru)==p[i] && status==0);
        cpu+=us(ru.ru_utime)+us(ru.ru_stime);
        switches+=ru.ru_nvcsw;
        if (ru.ru_maxrss>peak) peak=ru.ru_maxrss;
    }
    printf("FAN %d %d %ld %lld %ld %ld\n",hub,ITER,cpu,elapsed,switches,peak);
    return 0;
}
