/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "veto.h"
#include <time.h>
#define PROTECT "run/revival-storage-protection/"

static struct {
    const char *first, *last;
    unsigned slot, last_slot;
    uint64_t ns, generation, publication;
    char markers[7];
} diag;

int storage_reject(const char *id, unsigned slot)
{
    if(!diag.first){
        struct timespec now;
        if(!clock_gettime(CLOCK_MONOTONIC,&now))
            diag.ns=(uint64_t)now.tv_sec*1000000000+now.tv_nsec;
        diag.first=id;
        diag.slot=slot;
    }else{
        diag.last=id;
        diag.last_slot=slot;
    }
    return 1;
}

void storage_publication(uint64_t stamp)
{
    diag.publication=stamp;
}

/* The firmware ends compact status.json with this integer. Read only the
 * tail of a regular RAM file. No untrusted strings enter the reply. A
 * missing/noncanonical suffix yields zero, never an admission decision.
 * The generation is associated with status, not necessarily with gate. */
static uint64_t generation(int root)
{
    int fd=regular(root,PROTECT "status.json",O_NOFOLLOW);
    if(fd<0) return 0;
    char buf[64];
    struct stat s;
    ssize_t n=-1;
    if(!fstat(fd,&s) && s.st_size>0 && s.st_size<=65536){
        size_t size=s.st_size<64?(size_t)s.st_size:64;
        n=pread(fd,buf,size,s.st_size-size);
        if(n!=(ssize_t)size) n=-1;
    }
    if(close(fd) || n<1 || buf[n-1]!='}') return 0;
    static const char key[]=",\"evaluated_generation\":";
    ssize_t pos=n-1;
    while(pos && buf[pos-1]>='0' && buf[pos-1]<='9') --pos;
    if(pos<(ssize_t)sizeof(key)-1 || n-pos<2 || n-pos>20 || buf[pos]=='0' ||
       memcmp(buf+pos-(sizeof(key)-1),key,sizeof(key)-1)) return 0;
    uint64_t id=0;
    for(;pos<n-1;++pos) id=id*10+(unsigned)(buf[pos]-'0');
    return id<=INT64_MAX?id:0;
}

static char marker(int fd,const char *path)
{
    enum presence p=presence(fd,path);
    return p==PRESENT?'1':p==ABSENT?'0':'?';
}

/* The test driver holds an explicit rendezvous only in a fixture build.
 * It cannot alter the installed reader or supply a decision. */
#if defined(HEALTH_FIXTURE) && defined(STORAGE_BARRIER)
static void barrier(const char *where)
{
    const char *at=getenv("FIXTURE_POINT");
    if(!at || strcmp(at,where)) return;
    const char *in=getenv("FIXTURE_IN"), *out=getenv("FIXTURE_OUT");
    if(!in || !out) _exit(80);
    char ack;
    if(write(atoi(out),"!",1)!=1 ||
       read(atoi(in),&ack,1)!=1 || ack!='!') _exit(80);
}
#else
#define barrier(where) ((void)0)
#endif

static int storage_frame(int fd,char *out,size_t cap,const char *prefix,unsigned seq)
{
    diag.markers[4]=marker(fd,PROTECT "pending");
    diag.markers[5]=marker(fd,PROTECT "overflow");
    return snprintf(out,cap,"%s%u fail=storage,1 sd1=%s:%u,%s:%u,%" PRIu64
                    ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%s\n",
                    prefix,seq,diag.first?diag.first:"UNCLASSIFIED",diag.slot,
                    diag.last?diag.last:"NONE",diag.last_slot,diag.ns,
                    diag.generation,generation(fd),diag.publication,diag.markers);
}
