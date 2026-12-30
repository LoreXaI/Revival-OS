#include <stdlib.h>
#include <sys/wait.h>
#include <sys/mman.h>

/* Two independent descriptors on the same inode. 1 MiB exclusive per
 * writer, 2 MiB common. A complete page must match a writer of this
 * round at this exact offset. Never infer ordering between writers.
 */
enum { NROUND=24, B=262144 };
static long available(void)
{
    FILE *f=fopen("/proc/meminfo","r");
    long a=0;
    char line[128];
    check(f);
    while(fgets(line,sizeof(line),f))
        if(sscanf(line,"MemAvailable: %ld",&a)==1) break;
    check(!fclose(f) && a>0);
    return a;
}
static uint32_t pattern(unsigned round,unsigned page,unsigned writer){
    return 0x54000000u | (round<<16) | (page<<1) | writer;
}
static int write3(unsigned writer,unsigned round, int gate, int ready)
{
    uint32_t *p;
    check(!posix_memalign((void **)&p,4096,B));
    int f=open("out",O_WRONLY|O_DIRECT|O_SYNC);
    check(f>=0 && write(ready,"r",1)==1 && read(gate,buf,1)==1);
    for(unsigned b=0;b<12;b++){
        unsigned off=writer*M+b*B;
        for(unsigned j=0;j<B/4;j++)
            p[j]=pattern(round,(off+4*j)/4096,writer)^j;
        check(pwrite(f,p,B,off)==B);
    }
    check(!fsync(f) && !close(f));
    free(p);
    return 0;
}
static int inspect4(int fd,unsigned r)
{
    uint32_t *p;
    check(!posix_memalign((void **)&p,4096,B));
    for(unsigned i=0;i<16;i++){
        check(pread(fd,p,B,i*B)==B);
        for(unsigned j=0;j<B/4;j+=1024){
            unsigned pg=(i*B+4*j)/4096;
            unsigned w=(p[j]^j)&1;
            check((pg>=256 || !w) && (pg<768 || w));
            uint32_t expected=pattern(r,pg,w);
            for(unsigned k=j;k<j+1024;k++) check(p[k]==(expected^k));
        }
    }
    check(!pread(fd,p,4096,4*M));
    free(p);
    return 0;
}
static int overlap(int pressure)
{
    int l=open("/tmp/owner/root/out",O_RDWR);
    int input=open("in",O_RDONLY);
    check(l>=0 && input>=0);
    long init=available();
    check(init>32768);
    size_t bytes=pressure ? (size_t)(init-20480)*1024 : 0;
    unsigned char *mem=NULL;
    if(bytes) {
        mem=mmap(NULL,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        check(mem!=MAP_FAILED);
        for(size_t i=0;i<bytes;i+=4096)mem[i]=(i>>12)^0x69;
    }
    printf("RESERVE %ld %zu %ld\n",init,bytes,available());
    for(unsigned r=1;r<=NROUND;r++){
        int gate[2],ready[2],st;
        pid_t ids[2];
        check(!ftruncate(l,0) && !pipe(gate) && !pipe(ready));
        for(unsigned w=0;w<2;w++) {
            ids[w]=fork();
            check(ids[w]>=0);
            if(!ids[w]){
                close(gate[1]); close(ready[0]);
                _exit(write3(w,r,gate[0],ready[1]));
            }
        }
        close(gate[0]); close(ready[1]);
        check(read(ready[0],buf,1)==1 && read(ready[0],buf,1)==1);
        check(write(gate[1],"aa",2)==2);
        close(gate[1]); close(ready[0]);
        for(unsigned m=0;m<8;m++)
            check(pread(input,buf,M,((r*8+m)%32)*M)==M);
        for(int w=0;w<2;w++)
            check(waitpid(ids[w],&st,0)==ids[w] && WIFEXITED(st) && !WEXITSTATUS(st));
        struct stat s;
        check(!fstat(l,&s) && s.st_size==4*M && s.st_blocks==8192);
        int rd=open("out",O_RDONLY|O_DIRECT);
        check(rd>=0 && !inspect4(l,r) && !inspect4(rd,r) && !close(rd));
        check(!ftruncate(l,0) && !fstat(l,&s) && !s.st_blocks);
        printf("ROUND %u %ld\n",r,available());
    }
    if(mem){
        for(size_t i=0;i<bytes;i+=4096)check(mem[i]==(unsigned char)((i>>12)^0x69));
        check(!munmap(mem,bytes));
    }
    check(!close(input) && !close(l));
    printf("RELEASE %ld\n",available());
    return 0;
}
