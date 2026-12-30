// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <poll.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void)
{
    int p[2], st;
    if (pipe2(p,O_NONBLOCK)) return 10;
    pid_t pid=fork();
    if(pid<0) return 11;
    if(!pid){
        if(close(p[0]) || dup2(p[1],7)!=7 || (p[1]!=7 && close(p[1]))) _exit(12);
        execl("/mnt/sn","/mnt/sn","run",(char *)0);
        _exit(13);
    }
    if(close(p[1])) return 14;
    FILE *f=fopen("/run/probe-child","wx");
    if(!f || fprintf(f,"%d\n",pid)<1 || fclose(f)) return 15;
    for(;;){
        struct pollfd fd={.fd=p[0],.events=POLLIN};
        if(poll(&fd,1,24000)<1) return 16;
        char data[512];
        ssize_t n=read(p[0],data,sizeof(data));
        if(n<0) return 17;
        if(!n) break;
        if(write(1,data,n)!=n) return 18;
    }
    if(waitpid(pid,&st,0)!=pid || !WIFEXITED(st) || WEXITSTATUS(st)) return 19;
    return close(p[0])?20:0;
}
