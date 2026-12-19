/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Laboratory launcher. Requires the existing isolation and identity guards. */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
static volatile sig_atomic_t done;
static void finish(int n){(void)n;done=1;}
static long now(void){struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t))return 0;return t.tv_sec;}
/* No other children are started in this supervisor. Signal only our direct
 * descendants, including orphans adopted after the master is reaped. */
static void terminate_adopted(int sig){
    DIR *d=opendir("/proc"); if (!d) return;
    struct dirent *e;
    while ((e=readdir(d))){
        int pid=atoi(e->d_name); if(pid<2)continue;
        char path[64],line[256]; snprintf(path,sizeof(path),"/proc/%d/stat",pid);
        FILE *f=fopen(path,"r"); if(!f)continue;
        if(fgets(line,sizeof(line),f)){
            char *end=strrchr(line,')'); int parent;
            if(end && sscanf(end+1," %*c %d",&parent)==1 && parent==getpid())kill(pid,sig);
        }
        fclose(f);
    }
    closedir(d);
}
int main(int argc,char **argv){
    if(argc!=2 || chdir(argv[1]) || prctl(PR_SET_CHILD_SUBREAPER,1))return 2;
    struct sigaction action={.sa_handler=finish};sigemptyset(&action.sa_mask);
    sigaction(SIGTERM,&action,NULL);sigaction(SIGHUP,&action,NULL);sigaction(SIGINT,&action,NULL);sigaction(SIGPIPE,&action,NULL);
    pid_t owner=getpid(),master=fork(); if(master<0)return 2;
    if(!master){
        if(setsid()<0 || prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid()!=owner) _exit(3);
        int fd=open("/dev/null",O_RDWR);
        if(fd<0 || dup2(fd,0)<0 || dup2(fd,1)<0 || dup2(fd,2)<0)_exit(3);
        if(fd>2)close(fd);
        unsetenv("LD_LIBRARY_PATH");unsetenv("LD_PRELOAD");unsetenv("LD_AUDIT");unsetenv("REVIVAL_CCM_TRACE");
        setenv("REVIVAL_CCM_LAB","afalg",1);
        char conf[160],exe[160],logs[160];
        if(strlen(argv[1])>120)_exit(3);
        snprintf(conf,sizeof(conf),"%s/smb.conf",argv[1]);
        snprintf(exe,sizeof(exe),"%s/revival-lab-smb",argv[1]);
        snprintf(logs,sizeof(logs),"%s/state",argv[1]);
        /* Only the privately built isolated listener receives these probes. */
        char preload[320], timings[160], copies[160];
        snprintf(preload,sizeof(preload),"%s/../aead-timing.so:%s/../tx-buffers.so",argv[1],argv[1]);
        snprintf(timings,sizeof(timings),"%s/state/aead.csv",argv[1]);
        snprintf(copies,sizeof(copies),"%s/state/tx.csv",argv[1]);
#ifndef CLEAN_MEASURE
        int trace=open(timings,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(trace<0 || close(trace))_exit(3);
        trace=open(copies,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        if(trace<0 || close(trace))_exit(3);
        if(setenv("REVIVAL_SMB_AEAD_TIMINGS",timings,1) || setenv("REVIVAL_SMB_TX_LOG",copies,1))_exit(3);
#else
        snprintf(preload,sizeof(preload),"%s/../tx-buffers.so",argv[1]);
        unsetenv("REVIVAL_SMB_AEAD_TIMINGS");
        unsetenv("REVIVAL_SMB_TX_LOG");
#endif
        if(setenv("LD_PRELOAD",preload,1) || setenv("REVIVAL_SMB_TX",TX_MODE,1))_exit(3);
        execl(exe,exe,"-F","--no-process-group","-s",conf,"-l",logs,(char*)NULL);
        _exit(4);
    }
    long start=now();int success=0;
    printf("%d\n",master); fflush(stdout);
    while(!done && start && now()-start<720){
        siginfo_t status={0};
        if(waitid(P_PID,master,&status,WEXITED|WNOHANG|WNOWAIT)||status.si_pid)break;
        struct pollfd control={.fd=0,.events=POLLIN};
        int r=poll(&control,1,250);
        if(r<0 && errno==EINTR) continue;
        if(r){success=(r>0);break;}
    }
    /* Master PID remains ours until reaped. Its session cannot include
     * unrelated processes. Never use global process names for signals. */
    if(getpgid(master)==master)kill(-master,SIGTERM);
    kill(master,SIGTERM);
    for(int i=0;i<100;i++){
        pid_t ret;
        do ret=waitpid(-1,NULL,WNOHANG); while(ret>0);
        if(ret<0 && errno==ECHILD)return success?0:5;
        if(i%10==0)terminate_adopted(i>=50?SIGKILL:SIGTERM);
        usleep(100000);
    }
    return 6;
}
