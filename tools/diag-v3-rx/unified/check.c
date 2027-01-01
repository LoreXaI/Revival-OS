/* Only for the disposable no-NIC guest. Files and MD already supplied. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#define ASSERT_RX(x) do { if (!(x)) { fprintf(stderr, "UNIFIED FAIL %d errno=%d\n", __LINE__, errno); exit(1); } } while (0)
#define RX_CTRL "/proc/revival_rx2r"
#define RA_CTRL "/proc/revival_ra"
#define RW (O_RDWR | O_CLOEXEC | O_NOFOLLOW)
#define RO (O_RDONLY | O_CLOEXEC | O_NOFOLLOW)

static void exclusive(void)
{
    ASSERT_RX(open(RX_CTRL, RW) < 0 && errno == EBUSY);
    ASSERT_RX(open(RA_CTRL, RW) < 0 && errno == EBUSY);
}

static void snapshot(int c, unsigned mode, int rx)
{
    uint32_t v[8];
    ssize_t n = rx ? 28 : 32;
    ASSERT_RX(read(c,v,(size_t)n) == n);
    ASSERT_RX(v[0] == (rx ? 0x52583252U : 3U) && v[1] == mode);
    if (rx) ASSERT_RX(!v[2] && !v[3]);
    exclusive();
}

static int activate(int target, int rx)
{
    int c = open(rx ? RX_CTRL : RA_CTRL, RW);
    ASSERT_RX(c >= 0);
    snapshot(c,0,rx);
    const unsigned refused[] = {1,2,4,24,25,128,256};
    uint32_t v[8] = {0,(uint32_t)target};
    ssize_t n = rx ? 32 : 8;
    for (size_t j=0; j<sizeof(refused)/sizeof(*refused); ++j) {
        v[0] = refused[j];
        ASSERT_RX(write(c,v,(size_t)n) < 0 && errno == EINVAL);
    }
    v[0] = rx ? 3 : 23;
    ASSERT_RX(write(c,v,(size_t)n)<0 && errno==EINVAL);
    v[0] = rx ? 23 : 3;
    ASSERT_RX(write(c,v,(size_t)n-1)<0 && errno==EINVAL);
    ASSERT_RX(write(c,v,(size_t)n)==n);
    snapshot(c,v[0],rx);
    return c;
}

static int exercise(const char *file, const char *tmp)
{
    alarm(45);
    setbuf(stdout,NULL);
    int ra = open(file, RO);
    int rx = open(tmp, RO);
    ASSERT_RX(ra>=0 && rx>=0);
    ASSERT_RX(access("/proc/revival_hr", F_OK)<0 && errno==ENOENT);
    ASSERT_RX(access("/proc/revival_v3", F_OK)<0 && errno==ENOENT);
    unsigned zero[2]={0};
    for (int kind=0;kind<=1;kind++) {
        int target=kind ? rx : ra;
        int c=activate(target,kind);
        if (!kind) {
            ASSERT_RX(write(c,zero,sizeof(zero))==sizeof(zero));
            snapshot(c,0,kind);
        }
        int copy=fcntl(c,F_DUPFD_CLOEXEC,3);
        ASSERT_RX(copy>=0 && !close(c));
        exclusive();
        ASSERT_RX(!close(copy));
        printf("UNIFIED owner=%s duplicate=ok close=ok\n",kind?"RX":"RA");

        pid_t child=fork();
        ASSERT_RX(child>=0);
        if (!child) {
            (void)activate(target,kind);
            kill(getpid(),SIGKILL);
            _exit(1);
        }
        int status;
        ASSERT_RX(waitpid(child,&status,0)==child && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL);
        /* __fput may still be pending in delayed_fput. Never assume a timer expired. */
        int other=-1;
        for (int i=0;i<100;i++) {
            other=open(kind?RA_CTRL:RX_CTRL,RW);
            if (other>=0) break;
            ASSERT_RX(errno==EBUSY);
            usleep(10000);
        }
        ASSERT_RX(other>=0);
        snapshot(other,0,!kind);
        ASSERT_RX(!close(other));
        c=open(kind?RX_CTRL:RA_CTRL,RW);
        ASSERT_RX(c>=0);
        snapshot(c,0,kind);
        ASSERT_RX(!close(c));
        printf("UNIFIED owner=%s SIGKILL=ok opposite=ok reopen=ok\n",kind?"RX":"RA");
    }
    ASSERT_RX(!close(ra) && !close(rx));
    alarm(0);
    puts("PASS-UNIFIED");
    return 0;
}

#ifndef EMBED_UNIFIED
int main(int argc, char **argv)
{
    ASSERT_RX(argc==3);
    return exercise(argv[1],argv[2]);
}
#endif
