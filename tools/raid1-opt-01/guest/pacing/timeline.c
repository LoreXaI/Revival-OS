// SPDX-License-Identifier: GPL-3.0-or-later
// Reuse the frozen reader, counter edges and state queries.
#define main archived_main
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wreturn-type"
#include "../measure.c"
#pragma GCC diagnostic pop
#undef main

struct sample {
    number interval,read,verify,state,probe,offset;
    unsigned long long storage[2][4];
    int active;
};
static struct sample slices[64];

static void device(const char *path,number *dst){
    char *s=get(path);
    OK(sscanf(s,"%llu %*u %llu %llu %*u %*u %*u %*u %llu",
        &dst[0],&dst[1],&dst[2],&dst[3])==4);
}

static void edges(struct sample *s){
    device("/sys/block/sdb/stat",s->storage[0]);
    device("/sys/block/sdc/stat",s->storage[1]);
}

static void show(const struct sample *s){
    for(int j=0;j<2;j++)
        for(int k=0;k<4;k++)printf(" %llu",s->storage[j][k]);
}

int main(int argc,char **argv){
    struct utsname u;
    OK(argc==5 && !uname(&u) && !strcmp(u.release,"6.12.119-opt01"));
    OK(!strcmp(get(DIR "level"),"raid1\n") && idle());
    int check=strcmp(argv[1],"off")!=0;
    int sample=atoi(argv[2]);
    int delay=atoi(argv[3]);
    const char *path=argv[4];
    OK(delay>=0 && delay<=500000 && (sample==0 || sample==1));
    int flags=strcmp(path,"/tmp/ram")==0?0:O_DIRECT;
    int reader=open(path,O_RDONLY|flags);
    OK(reader>=0);
    int fd=check?open(DIR "sync_action",O_WRONLY):-1;
    OK(!check || fd>=0);
    memset(slices,0,sizeof(slices));
    memset(buf,0,sizeof(buf));
    printf("RUN %s %d %d %s %s",argv[1],sample,delay,path,get("/sys/block/md0/size"));
    struct sample initial={0};
    snap();
    number start=now(),last=start;
    if(check){
        OK(write(fd,"check",5)==5 && !close(fd));
        OK(!idle());
    }
    if(delay)usleep(delay);
    if(sample)edges(&initial);
    number ready=now();
    if(delay || sample)last=ready;
    for(unsigned i=0;i<64;i++){
        struct sample *s=&slices[i];
        number t=sample?now():0;
        OK(read(reader,buf,sizeof(buf))==(ssize_t)sizeof(buf));
        number r=sample?now():0;
        for(unsigned j=0;j<sizeof(buf);j++)
            OK(buf[j]==(unsigned char)(j*31+(j>>8)+i));
        number v=now();
        s->interval=v-last;
        s->offset=v-start;
        last=v;
        s->active=!idle();
        if(sample){
            number m=now();
            s->read=r-t;
            s->verify=v-r;
            s->state=m-v;
            if((i+1)%8==0)edges(s);
            s->probe=now()-m;
        }
    }
    OK(!close(reader));
    unsigned polls=0;
    while(!idle()){
        OK(polls++<12000);
        usleep(10000);
    }
    number stop=now();
    snap();
    printf("END %llu %llu %llu %u %llu",ready-start,last-start,stop-start,polls,start);
    show(&initial);
    puts("");
    for(unsigned i=0;i<64;i++){
        struct sample *s=&slices[i];
        printf("SL %u %llu %llu %llu %llu %llu %llu %d",i,s->interval,
               s->read,s->verify,s->state,s->probe,s->offset,s->active);
        if(sample && (i+1)%8==0)show(s);
        puts("");
    }
    if(check){
        OK(!strcmp(get(DIR "last_sync_action"),"check\n"));
        OK(!strcmp(get(DIR "mismatch_cnt"),"0\n"));
    }
    return 0;
}
