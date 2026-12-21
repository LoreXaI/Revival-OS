// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <time.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/poll.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
#include <fcntl.h>
#include <errno.h>
#include <stdint.h>
#include <signal.h>
static void fail(const char *s) {perror(s);exit(1);}
static uint64_t now(void){
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)) fail("clock");
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}
static int port(const char *name){
    int fd=posix_openpt(O_RDWR|O_NONBLOCK|O_NOCTTY|O_CLOEXEC);
    if(fd<0||grantpt(fd)||unlockpt(fd)||symlink(ptsname(fd),name)) fail("pty");
    // Keep a slave descriptor so that idle masters never spin on POLLHUP.
    if(open(name,O_RDWR|O_NOCTTY|O_CLOEXEC)<0) fail("slave");
    return fd;
}
static int mask;
static void notify(int sig){(void)sig;}
static void spawn(int bit,const char *label,const char *cmd){
    if(!(bit & mask))return;
    pid_t pid=fork();
    if(pid<0) fail("fork");
    if(!pid){
        char path[80];
        snprintf(path,sizeof(path),"/run/%s.log",label);
        int fd=open(path,O_WRONLY|O_CREAT|O_TRUNC,0600);
        if(fd<0||dup2(fd,1)<0||dup2(fd,2)<0)fail("log");
        close(fd);
        execl("/bin/sh","sh","-c",cmd,(char*)0);
        fail("exec");
    }
    printf("ROOT %s %d\n",label,pid);
}
static void mark(const char *label){
    FILE *f=fopen("/proc/stat","r");
    char line[256];
    unsigned long count=0;
    if(!f)fail("stat");
    while(fgets(line,sizeof line,f))if(sscanf(line,"processes %lu",&count)==1)break;
    fclose(f);
    printf("MARK %s %llu %lu\n",label,(unsigned long long)now(),count);
}
static void until(uint64_t deadline,int pic,int lcd){
    char buf[512];
    int status;
    pid_t pid;
    static uint64_t refresh;
    for(;;){
        if((mask&3)==1 && now()>=refresh){
            unsigned sec=now()/1000000000ULL;
            FILE *f=fopen("/run/revival-storage-health/thermal","w");
            if(!f)fail("cache");
            fprintf(f,"%u\n0 sdx 20 standby null null -\n1 sdy 21 standby null null -\n",sec);
            if(fclose(f))fail("cache");
            refresh=now()+30000000000ULL;
        }
        while((pid=waitpid(-1,&status,WNOHANG))>0)printf("ENDED %d %d\n",pid,status);
        uint64_t t=now();
        if(t>=deadline)break;
        struct pollfd p[2]={{pic,POLLIN,0},{lcd,POLLIN,0}};
        int n=poll(p,2,(int)((deadline-t+999999)/1000000));
        if(n<0 && errno!=EINTR) fail("poll");
        if(n>0 && p[0].revents&POLLIN){
            int r=read(pic,buf,sizeof buf);
            if(r>0){
                printf("ACT %llu %d %02x\n",(unsigned long long)now(),r,(unsigned char)buf[0]);
                if(write(pic,"\x74",1)!=1)fail("reply");
            }
        }
        if(n>0 && p[1].revents&POLLIN) {
            static int prev;
            int len=read(lcd,buf,sizeof buf);
            for(int j=0;j<len;j++){
                if(prev=='M' && buf[j]==6 && write(lcd,"S\005\000\000",4)!=4)fail("lcd");
                prev=buf[j];
            }
        }
    }
}
int main(int argc,char **argv){
    if(strstr(argv[0],"smartctl")){
        puts("Device is in STANDBY mode, exit(90)");
        return 90;
    }
    if(argc!=3||getpid()!=1||access("/proc/qk_idle",R_OK))return 1;
    setbuf(stdout,NULL);
    signal(SIGCHLD,notify);

    mask=atoi(argv[1]);
    int pic=port("/dev/ttyS1"),lcd=port("/dev/ttyS0");
    spawn(1,"thermal",(mask&2)?"cd /usr/libexec/revival/thermal && exec 7>/run/fan.lock && exec ./fan-guardian.sh /run ./qcontrol ./qcontrol-fan.lua ./thermal-checkpoint.sh 85000 --service /run/revival-thermal":"cd /usr/libexec/revival/thermal && exec 7>/run/fan.lock && exec ./fan-guardian.sh /run ./qcontrol ./qcontrol-fan.lua ./thermal-checkpoint.sh.solo 85000 --service /run/revival-thermal");
    if(!(mask&1))spawn(2,"storage","while :; do /usr/sbin/revival-storage-health thermal & sleep 30; done");
    spawn(4,"lcd","cd /usr/libexec/revival/chassis && exec ./qcontrol-lcd --direct -c ./a125-monitor.lua lcd-monitor");
    spawn(8,"supervise","sleep 4; exec /usr/sbin/revival-supervise run");
    spawn(16,"cron","exec crond -f -c /etc/cron/crontabs");
    spawn(32,"web","exec /qk-web");
    spawn(64,"samba","echo $$ >/run/revival-smb/managed.pid; echo read-write >/run/revival-smb/recovery-intent; exec /usr/libexec/revival/samba-s1/smbd -F --no-process-group -s /run/smb.conf");
    spawn(128,"torrent","cd /tmp && exec rtorrent -n -o system.daemon.set=true,dht.mode.set=disable,trackers.use_udp.set=no");
    spawn(256,"nfs","exec /qk-nfs");
    spawn(512,"log",". /etc/default/syslogd; syslogd -n $SYSLOGD_ARGS & exec klogd -n");
    spawn(1024,"ssh","exec /sbin/dropbear -F -E -s -j -k -p @QK_ADDR@:2222 -r /run/qk-host -P /run/dropbear.pid");
    uint64_t start=now()+16000000000ULL;
    until(start,pic,lcd);
    mark("open");
    const int cuts[]={8,11,30,60};
    for(size_t j=0;j<sizeof(cuts)/sizeof(*cuts);j++){
        if(cuts[j]>=atoi(argv[2])) break;
        until(start+1000000000ULL*cuts[j],pic,lcd);
        mark((const char*[]){"s8","s11","s30","s60"}[j]);
    }
    until(start+1000000000ULL*atoi(argv[2]),pic,lcd);
    mark("close");
    for(const char **p=(const char*[]){"state","chassis",NULL}; *p;p++){
        char path[80],line[256];
        snprintf(path,sizeof path,"/run/revival-thermal/%s",*p);
        FILE *f=fopen(path,"r");
        if(f){
            if(fgets(line,sizeof line,f))printf("BOUNDARY %s",line);
            fclose(f);
        }
    }
    if(fork()==0){for(;;)pause();}
    execl("/bin/sh","sh","/qk-end",(char*)0);
    fail("end");
    return 1;
}
