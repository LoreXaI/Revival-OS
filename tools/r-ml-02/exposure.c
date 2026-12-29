// SPDX-License-Identifier: GPL-3.0-or-later
#define main original_measure
#include "measure.c"
#undef main

struct edge { number at, sectors, end; };
static struct edge member_edge(void) {
    number sum=0;
    struct edge s={.at=now()};
    const char *files[]={"/sys/block/sdb/stat","/sys/block/sdc/stat"};
    for (unsigned i=0;i<2;++i) {
        unsigned long value;
        OK(sscanf(get(files[i]),"%*u %*u %lu",&value)==1);
        sum+=value;
    }
    s.sectors=sum;
    s.end=now();
    return s;
}

int main(int argc,char **argv){
    struct utsname u;
    OK(argc==2 && !uname(&u) && !strcmp(u.release,"6.12.119-opt01"));
    OK(!strcmp(get(DIR "level"),"raid1\n") && idle());
    int check=!strcmp(argv[1],"solo"), spread=!strcmp(argv[1],"spread");
    int late=!strcmp(argv[1],"late");
    unsigned n=check?0:((spread || !strcmp(argv[1],"short"))?64:1024);
    OK(n!=1024 || late || !strcmp(argv[1],"long"));
    int input=open("/tmp/data/payload",O_RDONLY|O_DIRECT);
    int fd=open(DIR "sync_action",O_WRONLY);
    OK(fd>=0 && input>=0);
    printf("BEGIN %s %s",argv[1],get("/sys/block/md0/size"));
    snap();
    number t[1024]={0},offset[1024]={0},start=now();
    OK(write(fd,"check",5)==5 && !close(fd));
    OK(!idle());
    if(late)OK(!usleep(125000));
    struct edge first=member_edge();
    number begin=now(),last=begin;
    for(unsigned i=0;i<n;i++){
        if(spread && i && i%8==0){
            number at=begin+(i/8)*375000000ULL, stamp=now();
            if(at>stamp)OK(!usleep((at-stamp)/1000));
        }
        number from=now();
        OK(pread(input,buf,sizeof(buf),(i%64)*sizeof(buf))==(ssize_t)sizeof(buf));
        for(unsigned j=0;j<sizeof(buf);j++)
            OK(buf[j]==(unsigned char)(j*31+(j>>8)+(i%64)));
        last=now();
        t[i]=last-from;
        offset[i]=from-start;
    }
    struct edge end=member_edge();
    int live=!idle();
    OK(!close(input));
    unsigned polls=0;
    while(!idle()){
        OK(polls++<12000);
        usleep(10000);
    }
    number stop=now();
    snap();
    printf("SPAN %llu %llu %llu %llu %llu %llu %llu %llu %llu %llu %u %u\n",
        start,first.at,first.sectors,first.end,begin,last,end.at,end.sectors,end.end,stop,live,polls);
    for(unsigned i=0;i<n;i++){
        if(i%32==0)printf("LAT %u",i);
        printf(" %llu %llu",offset[i],t[i]);
        if(i%32==31)puts("");
    }
    OK(!strcmp(get(DIR "last_sync_action"),"check\n"));
    OK(!strcmp(get(DIR "mismatch_cnt"),"0\n"));
    return 0;
}
