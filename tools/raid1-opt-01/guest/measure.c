// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
#include <time.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>

#define OK(t) do { if(!(t)){fprintf(stderr,"FAIL %d %d\n",__LINE__,errno);exit(1);} }while(0)
#define DIR "/sys/block/md0/md/"
typedef unsigned long long number;
static number now(void){
    struct timespec t;
    OK(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (number)t.tv_sec*1000000000+t.tv_nsec;
}
static char *get(const char *file){
    static char data[4096];
    int fd=open(file,O_RDONLY);
    OK(fd>=0);
    ssize_t n=read(fd,data,sizeof(data)-1);
    OK(n>0 && !close(fd));
    data[n]=0;
    return data;
}
static int idle(void){return !strcmp(get(DIR "sync_action"),"idle\n");}
static void snap(void){
    number stamp=now();
    char *cpu=get("/proc/stat");
    cpu[strcspn(cpu,"\n")]=0;
    printf("EDGE %llu %s\n",stamp,cpu);
    printf("B %s",get("/sys/block/sdb/stat"));
    printf("C %s",get("/sys/block/sdc/stat"));
}
static unsigned char buf[131072] __attribute__((aligned(4096)));

int main(int argc,char **argv){
    struct utsname u;
    OK(argc==2 && !uname(&u) && !strcmp(u.release,"6.12.119-opt01"));
    OK(!strcmp(get(DIR "level"),"raid1\n") && idle());
    int mixed=!strcmp(argv[1],"mixed");
    int repair=!strcmp(argv[1],"repair");
    OK(mixed || repair || !strcmp(argv[1],"check"));
    int input=-1;
    if(mixed){
        input=open("/tmp/data/payload",O_RDONLY|O_DIRECT);
        OK(input>=0);
    }
    int fd=open(DIR "sync_action",O_WRONLY);
    OK(fd>=0);
    number chunks[64]={0};
    printf("BEGIN %s %s",argv[1],get("/sys/block/md0/size"));
    snap();
    number start=now(),last=start,max=0;
    OK(write(fd,repair?"repair":"check",repair?6:5)==(repair?6:5));
    OK(!close(fd));
    OK(!idle());
    unsigned overlap=0;
    if(mixed){
        for(unsigned i=0;i<64;i++){
            OK(read(input,buf,sizeof(buf))==(ssize_t)sizeof(buf));
            for(unsigned j=0;j<sizeof(buf);j++)
                OK(buf[j]==(unsigned char)(j*31+(j>>8)+i));
            number t=now();
            chunks[i]=t-last;
            if(chunks[i]>max)max=chunks[i];
            last=t;
            if(!idle())overlap++;
        }
        OK(!close(input) && overlap);
    }
    unsigned polls=0;
    while(!idle()){
        OK(polls++<12000);
        usleep(10000);
    }
    number stop=now();
    snap();
    printf("RESULT %llu %llu %llu %u %u\n",stop-start,last-start,max,overlap,polls);
    if(mixed){
        printf("READER");
        for(unsigned i=0;i<64;i++)printf(" %llu",chunks[i]);
        puts("");
    }
    OK(!strcmp(get(DIR "last_sync_action"),repair?"repair\n":"check\n"));
    OK(!strcmp(get(DIR "mismatch_cnt"),"0\n"));
    return 0;
}
