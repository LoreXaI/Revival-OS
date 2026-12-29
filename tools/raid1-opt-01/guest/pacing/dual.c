// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <sys/wait.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <string.h>

#define OK(t) do { if(!(t)) {perror(#t); exit(1);} } while(0)
static unsigned char chunk[65536] __attribute__((aligned(4096)));

static unsigned long long stamp(void){
    struct timespec t;
    OK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (unsigned long long)t.tv_sec*1000000000+t.tv_nsec;
}
static void consume(int intermittent){
    int fd=open("/tmp/data/payload",O_DIRECT|O_RDONLY);
    OK(fd>=0);
    unsigned long long start=stamp(),lengths[128];
    for(unsigned i=0;i<128;i++){
        unsigned long long t=stamp();
        OK(pread(fd,chunk,sizeof(chunk),i*sizeof(chunk))==(ssize_t)sizeof(chunk));
        lengths[i]=stamp()-t;
        for(unsigned j=0;j<sizeof(chunk);j++)
            OK(chunk[j]==(unsigned char)(j*31+(j>>8)+i/2));
        if(intermittent && i<127)usleep(2000);
    }
    OK(!close(fd));
    printf("DUAL %d %llu",intermittent,stamp()-start);
    for(unsigned i=0;i<128;i++)printf(" %llu",lengths[i]);
    puts("");
    fflush(stdout);
}
int main(void){
    int status;
    pid_t pid=fork();
    OK(pid>=0);
    consume(!pid);
    if(pid){
        OK(waitpid(pid,&status,0)==pid);
        OK(WIFEXITED(status) && WEXITSTATUS(status)==0);
    }
    return 0;
}
