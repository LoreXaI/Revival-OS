/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Isolated S1 test only. All inputs are published synthetic fixtures. */
#define _GNU_SOURCE
#include "tx.h"
#include <nettle/ccm.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#define MUST(x) do { if (!(x)) { fprintf(stderr,"S1_VETO %d\n",__LINE__); exit(1); } } while(0)
typedef unsigned long long ns;
typedef enum outcome (*transform)(struct tx *,const uint8_t *);
typedef void (*prepare)(uint8_t *,const uint8_t *,unsigned,unsigned);
#define DECL(v) extern enum outcome tx_##v(struct tx *, const uint8_t *); \
    extern void ram_##v(uint8_t *,const uint8_t *,unsigned,unsigned); \
    extern void check_##v(void)
DECL(REF); DECL(CTR); DECL(U4); DECL(U8);
static const char *names[]={"REF","CTR","U4","U8"};
static const prepare prep[]={ram_REF,ram_CTR,ram_U4,ram_U8};
static const transform run[]={tx_REF,tx_CTR,tx_U4,tx_U8};
static const int order[][4]={{0,1,2,3},{3,2,1,0},{2,0,3,1},{1,3,0,2}};
enum { N=49, M=1048576, LEN=M+80 };
static ns now(clockid_t id)
{
    struct timespec t;
    MUST(clock_gettime(id,&t)==0);
    return t.tv_sec*1000000000ULL+t.tv_nsec;
}
static ns ticks(void)
{
    FILE *f=fopen("/proc/stat","r");
    ns u,n,s,i,w,h,q,t;
    MUST(f && fscanf(f,"cpu %llu %llu %llu %llu %llu %llu %llu %llu",
                     &u,&n,&s,&i,&w,&h,&q,&t)==8 && fclose(f)==0);
    return u+n+s+h+q+t;
}
static _Alignas(32) uint8_t buf[BATCH+64];
static uint8_t nonce[NONCE];
static void ram_check(void)
{
    check_REF(); check_CTR(); check_U4(); check_U8();
    uint8_t *expect=malloc(BATCH);
    MUST(expect);
    for(unsigned i=0;i<N;i++) {
        nonce[0]=i;
        for(unsigned j=0;j<9;j++) {
            unsigned n=j<8?BATCH:LEN+BLOCK-8*BATCH;
            for(unsigned k=0;k<n;k+=BLOCK) {
                unsigned c=(j*BATCH+k)/BLOCK;
                expect[k]=3;
                memcpy(expect+k+1,nonce,NONCE);
                for(unsigned b=0;b<4;b++) expect[k+15-b]=c>>(8*b);
            }
            for(int v=0;v<4;v++) {
                prep[v](buf+32,nonce,j*BATCH/BLOCK,n);
                MUST(!memcmp(buf+32,expect,n));
            }
        }
    }
    free(expect);
}
static void ram_run(int v)
{
    for(unsigned i=0;i<N;i++) {
        nonce[0]=i;
        for(unsigned j=0;j<9;j++)
            prep[v](buf+32,nonce,j*BATCH/BLOCK,j<8?BATCH:LEN+BLOCK-8*BATCH);
    }
}
struct item {
    struct tx t;
    uint8_t key[BLOCK],tag[BLOCK],header[64],body[16],tf[52];
};
static struct item data[N];
static uint8_t *arena,*plain,*ref;
static void le(uint8_t *p,unsigned n)
{
    for(unsigned j=0;j<4;j++) p[j]=n>>(8*j);
}
static void make_plain(unsigned id)
{
    memset(plain,0,80);
    memcpy(plain,"\xfeSMB",4);
    plain[4]=64; plain[12]=8; plain[16]=1; plain[64]=17; plain[66]=80;
    le(plain+68,M);
    for(unsigned j=80;j<LEN;j++) plain[j]=j^(j>>13)^id;
}
static void prefill(void)
{
    memset(data,0,sizeof data);
    for(unsigned i=0;i<N;i++) {
        unsigned id=300+i;
        struct item *a=data+i;
        struct tx *t=&a->t;
        atomic_init(&t->gate,PENDING);
        t->batch=BATCH; t->length=LEN; t->count=3; t->tag=a->tag;
#ifdef OFFLINE_CHECKS
        t->provider=NETTLE_FIXTURE;
#endif
        a->key[0]=id;
        memcpy(a->tf,"\xfdSMB",4);
        memset(a->tf+4,0xa5,BLOCK);
        le(a->tf+20,id); le(a->tf+36,LEN);
        a->tf[42]=1; a->tf[44]=42;
        memcpy(t->tf,a->tf,sizeof a->tf);
        make_plain(id);
        memcpy(a->header,plain,64);
        memcpy(a->body,plain+64,16);
        uint8_t *p=arena+i*(M+32)+1;
        p[-1]=0x57; p[M]=0x92;
        memcpy(p,plain+80,M);
        t->v[0]=(struct iovec){a->header,64};
        t->v[1]=(struct iovec){a->body,16};
        t->v[2]=(struct iovec){p,M};
    }
}
static void verify(void)
{
    for(unsigned i=0;i<N;i++) {
        struct item *a=data+i;
        const struct counters *s=&a->t.stats;
        MUST(atomic_load(&a->t.gate)==PUBLISHED);
        MUST(s->cbc==9 && s->ecb==9 && s->cbc_bytes==LEN+PREFIX &&
             s->ecb_bytes==LEN+BLOCK && s->gathered==BATCH-PREFIX &&
             s->last_cbc==LEN+PREFIX-8*BATCH && s->last_ecb==LEN+BLOCK-8*BATCH &&
             s->largest==BATCH && s->wipe==BATCH+32 && s->xored==LEN);
#ifndef OFFLINE_CHECKS
        MUST(s->setup==6 && s->accepts==2 && s->sends==18 &&
             s->receives==18 && s->closes==4);
#endif
        unsigned id=300+i;
        make_plain(id);
        uint8_t key[BLOCK]={id},*aad=a->tf+20;
        struct ccm_aes128_ctx ctx;
        ccm_aes128_set_key(&ctx,key);
        ccm_aes128_encrypt_message(&ctx,NONCE,aad,AAD,aad,BLOCK,LEN+BLOCK,ref,plain);
        explicit_bzero(&ctx,sizeof ctx);
        uint8_t *p=arena+i*(M+32)+1;
        MUST(!memcmp(a->header,ref,64) && !memcmp(a->body,ref+64,16));
        MUST(!memcmp(p,ref+80,M) && p[-1]==0x57 && p[M]==0x92);
        MUST(!memcmp(a->tag,ref+LEN,BLOCK) && !memcmp(a->t.tf+4,ref+LEN,BLOCK));
        MUST(!memcmp(a->t.tf,a->tf,4) && !memcmp(a->t.tf+20,aad,AAD));
    }
}
static void dose(int tx,int r,int k)
{
    const int v=order[r][k];
    ns end[N];
    struct rusage a,b;
    ns p=now(CLOCK_MONOTONIC);
    if(tx) prefill();
    ns pre=now(CLOCK_MONOTONIC)-p;
    ns t=ticks();
    MUST(getrusage(RUSAGE_SELF,&a)==0);
    ns c=now(CLOCK_PROCESS_CPUTIME_ID),w=now(CLOCK_MONOTONIC);
    if(tx) {
        for(int i=0;i<N;i++) {
            MUST(run[v](&data[i].t,data[i].key)==SEALED);
            end[i]=now(CLOCK_MONOTONIC);
        }
    } else ram_run(v);
    ns wall=now(CLOCK_MONOTONIC)-w,cpu=now(CLOCK_PROCESS_CPUTIME_ID)-c;
    MUST(getrusage(RUSAGE_SELF,&b)==0);
    ns t1=ticks();
    MUST(t1>=t && b.ru_majflt==a.ru_majflt && wall && cpu);
    ns z=now(CLOCK_MONOTONIC);
    if(tx) verify();
    ns oracle=now(CLOCK_MONOTONIC)-z;
    printf("ROW %d %d %s %llu %llu %llu %llu %llu %llu %ld %ld %ld\n",
           r,k,names[v],pre,cpu,wall,t,t1,oracle,b.ru_minflt-a.ru_minflt,
           b.ru_nvcsw-a.ru_nvcsw,b.ru_nivcsw-a.ru_nivcsw);
    if(tx) {
        printf("NS");
        for(int i=0;i<N;i++) printf(" %llu",end[i]-(i?end[i-1]:w));
        puts("");
    }
    MUST(!fflush(stdout));
}
int main(int argc,char **argv)
{
    if(argc!=2 || (strcmp(argv[1],"ram") && strcmp(argv[1],"tx"))) return 2;
    int tx=!strcmp(argv[1],"tx");
    alarm(tx?160:12);
    MUST(sysconf(_SC_CLK_TCK)==100);
#ifdef OFFLINE_CHECKS
    printf("DRY ");
#endif
    printf("S1V1 %s 49 100\n",argv[1]);
    MUST(!fflush(stdout));
    if(tx) {
        arena=malloc(N*(M+32)); plain=malloc(LEN); ref=malloc(LEN+BLOCK);
        MUST(arena && plain && ref);
    } else ram_check();
    for(int r=0;r<(tx?2:4);r++)
        for(int k=0;k<4;k++) dose(tx,r,k);
    struct rusage u;
    MUST(!getrusage(RUSAGE_SELF,&u));
    FILE *status=fopen("/proc/self/status","r");
    long peak=0;
    if(status) {
        char line[256];
        while(fgets(line,sizeof line,status))
            if(sscanf(line,"VmPeak: %ld",&peak)==1) break;
        MUST(!fclose(status));
    }
    printf("DONE %d %ld %ld %ld\n",tx?8:16,u.ru_maxrss,peak,u.ru_majflt);
    return fflush(stdout) ? 1:0;
}
