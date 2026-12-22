/* SPDX-License-Identifier: GPL-3.0-or-later */
/* A private QEMU listener, never bound to the host. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <stdio.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t server = -1;
static void drop_listener(int sig) {
    (void)sig;
    if (server >= 0) close(server);
    server = -1;
}

static long us(struct timeval v) { return 1000000L*v.tv_sec+v.tv_usec; }

int main(int argc, char **argv)
{
    if (getppid()!=1 && (argc!=3 || strcmp(argv[1],"listen"))) return 1;
    if (argc==3 && !strcmp(argv[1],"listen")) {
        if (setgid(1002) || setuid(1002)) return 2;
        struct sockaddr_in addr={.sin_family=AF_INET, .sin_port=htons(8443)};
        int fd=socket(AF_INET, SOCK_STREAM,0);
        if (inet_pton(AF_INET, argv[2], &addr.sin_addr)!=1 || fd<0 ||
            bind(fd,(struct sockaddr *)&addr,sizeof(addr)) || listen(fd,1)) return 3;
        server=fd;
        if (signal(SIGUSR1,drop_listener)==SIG_ERR) return 7;
        for (;;) pause();
    }
    if (argc!=2) return 4;
    pid_t pid=fork();
    if (!pid) {
        execl("/bin/sh","sh","/body",argv[1],(char *)0);
        _exit(10);
    }
    struct rusage ru;
    int status;
    if (pid<0 || wait4(pid,&status,0,&ru)!=pid || !WIFEXITED(status) || WEXITSTATUS(status)) return 5;
    printf("COST %s %ld %ld %ld %ld %ld\n",argv[1],us(ru.ru_utime),us(ru.ru_stime),ru.ru_maxrss,ru.ru_nvcsw,ru.ru_nivcsw);
    return 0;
}
