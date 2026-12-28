/* SPDX-License-Identifier: GPL-3.0-or-later */
/* PID 1 on VersatilePB only. Reuse MEM-04 data pattern, eviction and snapshots. */
#define main mem04_original
#include "../mem04/storage.c"
#undef main
#include <sys/wait.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/uio.h>

struct operation {
    char id;
    int kib, advice, ahead, lead;
};
#define S POSIX_FADV_SEQUENTIAL
#define R POSIX_FADV_RANDOM
static const struct operation ops[]={
    {'A',128,0,0,0},{'B',128,S,0,0},{'C',256,0,0,0},
    {'D',512,0,0,0},{'E',1024,0,0,0},{'F',128,0,512,0},
    {'G',128,0,1024,0},{'H',512,R,0,0},{'I',1024,R,0,0},
    {'J',128,R,512,0},{'K',128,R,1024,0},
    {'L',128,S,512,0},{'M',128,S,1024,0},
    {'N',64,0,0,0},{'O',128,0,256,0},{'P',128,0,512,512},
    {'Q',128,0,1024,1024},{'T',128,0,512,0}, /* readahead */
    {'V',512,0,0,0}, /* readv */
};
struct result {
    ns start,finish,proc,advice_ns,dt[MAX];
    long calls,hints,voluntary,involuntary;
};
static unsigned char buf[M], pattern[M];
static struct snap before,after;
static char vm[2][16384];
static void edge(struct snap *s,int i) {
    sample("/proc/vmstat",vm[i],sizeof(vm[i]),0);
    snap(s);
}
static void emit_edge(struct snap *s,int i) {
    print_snap(s);
    printf("MC VM\n%sMC END\n",vm[i]);
}
static void init_file(int f) {
    int fd=open(names[f],O_CREAT|O_EXCL|O_WRONLY,0600);
    CHECK(fd>=0);
    for(int i=0;i<sizes[f]*8;i++) block(fd,f,i,0,1);
    CHECK(!fsync(fd)&&!close(fd));
}
static void reader(int f,const struct operation *op,int volume,int offset,struct result *r) {
    struct rusage a,b;
    CHECK(!getrusage(RUSAGE_SELF,&a));
    int len=op->kib*1024;
    ns cpu=stamp(CLOCK_PROCESS_CPUTIME_ID);
    ns last=r->start=stamp(CLOCK_MONOTONIC);
    int fd=open(names[f],O_RDONLY);
    CHECK(fd>=0 && lseek(fd,offset*M,SEEK_SET)==offset*M);
    if(op->advice) CHECK(!posix_fadvise(fd,0,0,op->advice));
    for(int i=0;i<volume;i++) {
        for(int j=0;j<8;j++){
            uint32_t head[3]={f,(offset+i)*8+j,0};
            memcpy(pattern+j*B,head,sizeof(head));
        }
        for(int j=0;j<M;j+=len) {
            int pos=i*M+j;
            if(op->ahead && !(pos%(op->ahead*1024))) {
                int start=offset*M+pos+op->lead*1024;
                ns t=stamp(CLOCK_MONOTONIC);
                if(op->id=='T') CHECK(!readahead(fd,start,op->ahead*1024));
                else CHECK(!posix_fadvise(fd,start,op->ahead*1024,POSIX_FADV_WILLNEED));
                r->advice_ns+=stamp(CLOCK_MONOTONIC)-t;
                r->hints++;
            }
            if(op->id=='V') {
                struct iovec vec4[4];
                for(int v=0;v<4;v++) vec4[v]=(struct iovec){buf+j+v*B,B};
                CHECK(readv(fd,vec4,4)==len);
            } else CHECK(read(fd,buf+j,len)==len);
            r->calls++;
            CHECK(!memcmp(buf+j,pattern+j,len));
        }
        ns now=stamp(CLOCK_MONOTONIC);
        r->dt[i]=now-last;
        last=now;
    }
    CHECK(!close(fd));
    r->finish=stamp(CLOCK_MONOTONIC);
    r->proc=stamp(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    CHECK(!getrusage(RUSAGE_SELF,&b));
    r->voluntary=b.ru_nvcsw-a.ru_nvcsw;
    r->involuntary=b.ru_nivcsw-a.ru_nivcsw;
}
static void output(struct result *r,int n) {
    printf("MC READ %lld %lld %lld %lld %ld %ld %ld %ld",r->start,r->finish,r->proc,
           r->advice_ns,r->calls,r->hints,r->voluntary,r->involuntary);
    for(int j=0;j<n;j++) printf(" %lld",r->dt[j]);
    puts("");
}
static void trial(char mode,int round,int index,int n,int prior,int concurrent) {
    const struct operation *op=&ops[index];
    struct result front={0},background={0},tmp;
    evict(0);
    evict(1);
    for(int i=0;i<prior;i++) {
        memset(&tmp,0,sizeof(tmp));
        reader(mode=='W',ops,mode=='W'?n:24,0,&tmp);
    }
    if(mode=='W') CHECK(pages(1)>=n*256);
    int fds[2],ready[2],go[2],status;
    pid_t pid=-1;
    char c=0;
    if(concurrent) {
        CHECK(!pipe(fds)&&!pipe(ready)&&!pipe(go));
        pid=fork();
        CHECK(pid>=0);
        if(!pid) {
            close(fds[0]); close(go[1]); close(ready[0]);
            CHECK(write(ready[1],"r",1)==1 && read(go[0],&c,1)==1);
            reader(concurrent==2,ops,16,0,&front);
            CHECK(write(fds[1],&front,sizeof(front))==sizeof(front));
            _exit(0);
        }
        close(fds[1]);close(ready[1]);close(go[0]);
        CHECK(read(ready[0],&c,1)==1);
    }
    edge(&before,0);
    if(mode!='W') CHECK(!before.pages[1]);
    if(concurrent) CHECK(write(go[1],"g",1)==1);
    reader(1,op,n,0,&background);
    if(concurrent) {
        CHECK(read(fds[0],&front,sizeof(front))==sizeof(front));
        CHECK(waitpid(pid,&status,0)==pid && !status);
        close(fds[0]);close(ready[0]);close(go[1]);
    }
    edge(&after,1);
    printf("MC ROW %c %d %c %d %d %d\n",mode,round,op->id,n,prior,concurrent);
    output(&background,n);
    if(concurrent) output(&front,16);
    emit_edge(&before,0);
    emit_edge(&after,1);
    if(mode=='C'){
        struct result reuse={0};
        reader(0,ops,24,0,&reuse);
        output(&reuse,24);
        snap(&after);print_snap(&after);
    }
}
int main(void) {
    if(getpid()!=1) return 1;
    struct utsname u;
    CHECK(!uname(&u) && !strcmp(u.release,"6.12.119-arm926-md-lab") && !strncmp(u.machine,"armv5",5));
    CHECK(sysconf(_SC_PAGESIZE)==4096);
    CHECK(!mount("proc","/proc","proc",0,NULL));
    CHECK(!mount("sysfs","/sys","sysfs",0,NULL));
    CHECK(!mount("/dev/sdb","/data","ext4",MS_NOATIME,"noinit_itable"));
    const char *attrs[]={"max_sectors_kb","max_hw_sectors_kb","max_segment_size","max_segments",
        "read_ahead_kb","logical_block_size","physical_block_size","minimum_io_size","optimal_io_size",
        "dma_alignment","nomerges","nr_requests","scheduler","../device/queue_depth","iosched/fifo_batch"};
    for(unsigned i=0;i<sizeof(attrs)/sizeof(*attrs);i++){
        char p[128],str[256]={0};
        CHECK(snprintf(p,sizeof(p),"/sys/block/sdb/queue/%s",attrs[i])>0);
        if(!access(p,R_OK)) {
            sample(p,str,sizeof(str),0);
            printf("MC ATTR %s %s",attrs[i],str);
        }
    }
    for(unsigned i=0;i<B/4;i++) expected[i]=(i*2654435761u)^0xa5a5a5a5u;
    for(int i=0;i<8;i++)memcpy(pattern+i*B,expected,B);
    memset(buf,123,sizeof(buf));
    for(int f=0;f<3;f++)init_file(f);
    int fd=open("/data",O_RDONLY|O_DIRECTORY);
    CHECK(fd>=0&&!syncfs(fd)&&!close(fd));
    int total=sizeof(ops)/sizeof(*ops);
    int subset[]={0,1,3,4,5,6};
    for(int round=0;round<2;round++){
        for(int k=0;k<total;k++)trial('A',round,round?total-1-k:k,16,0,0);
        for(int k=0;k<6;k++){
            int index=subset[round?5-k:k];
            trial('D',round,index,16,0,1);
            trial('U',round,index,16,0,2);
            trial('W',round,index,16,1,0);
            trial('X',round,index,1,0,0);
        }
    }
    int doses[]={48,96,128};
    for(int j=0;j<3;j++)
        for(int prior=1;prior<=2;prior++)
            for(int i=0;i<2;i++)trial('C',0,prior==1?i:1-i,doses[j],prior,0);
    evict(0);evict(1);
    CHECK(!umount("/data"));
    puts("MC CLOSED");fflush(stdout);
    reboot(RB_AUTOBOOT);return 1;
}
