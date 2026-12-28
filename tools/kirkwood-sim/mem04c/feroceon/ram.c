// SPDX-License-Identifier: GPL-2.0-only
/* Independent userspace RAM test. Reuse the qualified page predicates. */
#define main offline_test_only
#include "../page.c"
#undef main
#include <sys/resource.h>

enum { DOSE=1024, PASSES=4 };
static unsigned char pool[513*P] __attribute__((aligned(P)));
static const struct layout {int pages, gap;} layouts[]={
    {1,16},{1,17},{16,16},{16,17},{16,256},{16,257},{256,256},{256,257}
};
enum { L=sizeof(layouts)/sizeof(*layouts) };
struct row {
    uint64_t wall,cpu;
    long min,maj,vol,inv;
    int pass,i,k;
};
static struct row rows[L*PASSES*COUNT];

static uint64_t mono(void)
{
    struct timespec t;
    REQUIRE(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}

static void trial(int i,int k,int pass,struct row *r)
{
    struct rusage a,b;
    predicate volatile f=methods[k];
    int pages=layouts[i].pages, gap=layouts[i].gap;
    REQUIRE(pages<=gap && gap+pages<=513 && DOSE%pages==0);
    for(int j=pages-1;j>=0;j--)
        REQUIRE(!f(pool+j*P,pool+(j+gap)*P,P));
    REQUIRE(!getrusage(RUSAGE_SELF,&a));
    uint64_t wall=mono(),cpu=ns();
    for(int left=DOSE;left>0;left-=pages)
        for(int j=pages-1;j>=0;j--)
            REQUIRE(!f(pool+j*P,pool+(j+gap)*P,P));
    cpu=ns()-cpu;
    wall=mono()-wall;
    REQUIRE(!getrusage(RUSAGE_SELF,&b));
    *r=(struct row){wall,cpu,b.ru_minflt-a.ru_minflt,b.ru_majflt-a.ru_majflt,
        b.ru_nvcsw-a.ru_nvcsw,b.ru_nivcsw-a.ru_nivcsw,pass,i,k};
}

int main(int argc,char **argv)
{
    REQUIRE(argc==2 && !strcmp(argv[1],"ram-v1") && getpid()!=1);
    alarm(12);
    REQUIRE(COUNT==5 && sysconf(_SC_PAGESIZE)==P);
    for(size_t j=0;j<sizeof(pool);j++)
        pool[j]=(unsigned char)((j%P)*97u+(j%P)/256u);
    for(int j=0;j<P;j++) {
        unsigned char *b=pool+P;
        b[j]^=1u<<(j%8);
        check(pool,b,P,1);
        b[j]=pool[j];
    }
    check(pool,pool+P,P,0);
    pool[P+3584]^=1;
    check(pool,pool+P,3584,0);
    check(pool,pool+P,3585,1);
    pool[P+3584]=pool[3584];
    memset(rows,0,sizeof(rows));
    int n=0;
    for(int pass=0;pass<PASSES;pass++)
        for(int j=0;j<L;j++){
            int i=(pass&1)?L-1-j:j;
            for(int t=0;t<COUNT;t++){
                int k=(i+(pass/2)*2+((pass&1)?COUNT-1-t:t))%COUNT;
                trial(i,k,pass,&rows[n++]);
            }
        }
    for(int j=1;j<513;j++) check(pool,pool+j*P,P,0);
    printf("RAM1 %u %d %d\n",tests,n,DOSE);
    for(int j=0;j<n;j++) {
        struct row r=rows[j];
        printf("%d %d %d %d %d %llu %llu %ld %ld %ld %ld\n",
            r.pass,r.i,layouts[r.i].pages,layouts[r.i].gap,r.k,
            (unsigned long long)r.wall,(unsigned long long)r.cpu,
            r.min,r.maj,r.vol,r.inv);
    }
    REQUIRE(puts("RAM1 DONE")>=0 && !fflush(stdout));
    return 0;
}
