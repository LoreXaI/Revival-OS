/* SPDX-License-Identifier: GPL-2.0 */
/* ARM LE only. stderr: READY, STOPPED. stdin: exact 'S'. stdout: raw. */
#include <errno.h>
#include <signal.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>

static int send_all(const void *src, size_t n)
{
    const char *p = src;
    while (n) {
        ssize_t out = write(1, p, n);
        if (out <= 0) return 1;
        p += out; n -= out;
    }
    return 0;
}

int main(int argc, char **argv)
{
    uint32_t cmd[4], stop[4] = {0}, h[16];
    struct pollfd ctl = { .fd = 0, .events = POLLIN };
    unsigned char buf[8192];
    int fd;
    if (argc != 5) return 2;
    for (int i=0; i<4; i++) {
        char *end;
        errno = 0;
        if (!argv[i+1][0] || strspn(argv[i+1],"0123456789") != strlen(argv[i+1])) return 2;
        unsigned long v = strtoul(argv[i+1], &end, 10);
        if (*end || errno || v > 65535) return 2;
        cmd[i] = v;
    }
    sigset_t signals;
    sigemptyset(&signals);
    sigaddset(&signals, SIGALRM);
    if (signal(SIGALRM, SIG_DFL)==SIG_ERR || sigprocmask(SIG_UNBLOCK,&signals,NULL)) return 2;
    alarm(58);
    fd = open("/proc/revival_hr", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 || write(fd, cmd, sizeof(cmd)) != sizeof(cmd)) return 3;
    if (fprintf(stderr,"READY\n") < 0) return 4;
    if (poll(&ctl, 1, cmd[3]+1000) != 1 ||
        !(ctl.revents & POLLIN) || read(0, buf, 2) != 1 || *buf != 'S') return 5;
    if (write(fd, stop, sizeof(stop)) != sizeof(stop) ||
        read(fd,h,64) != 64 || h[0]!=0x31305950 || h[1]!=2 ||
        memcmp(h+2, cmd, 12) || h[5]>h[4] || send_all(h,64)) return 6;
    size_t left = 64*h[5];
    while (left) {
        ssize_t n = read(fd,buf,left<sizeof(buf) ? left : sizeof(buf));
        if (n<=0 || send_all(buf,n)) return 7;
        left -= n;
    }
    if (read(fd,buf,1)!=0 || close(fd)) return 8;
    fprintf(stderr,"STOPPED %u %u %u\n", h[5],h[6],h[7]);
    return h[6] || h[7]!=1 ? 9 : 0;
}
