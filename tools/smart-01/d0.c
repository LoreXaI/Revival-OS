/* Synthetic guest only. No nodes accepted. Separate from the power-only mock. */
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "storage-power.h"
#include "data.h"

static void negatives(void)
{
    struct reading r;
    unsigned char p[512]={1,[2]=194,[7]=33,[363]=247,[367]=16,[373]=255,[375]=105,[376]=1};
    for (unsigned i=0;i<511;i++) p[511]-=p[i];
    assert(decode_data(p,&r) && r.extended_min==361 && r.remaining_tenths==7);
    p[511]^=1;
    assert(!decode_data(p,&r));
    p[511]^=1;
#define BAD(i,x) do {unsigned char q[512];memcpy(q,p,512);q[511]+=q[i]-(x);q[i]=(x);assert(!decode_data(q,&r));} while(0)
    BAD(0,0); BAD(1,1); BAD(2,190); BAD(7,0); BAD(7,100); BAD(8,1); BAD(14,194);
    BAD(363,0); BAD(363,250); BAD(367,0); BAD(373,0); BAD(376,0);
    puts("PASS D0 checksum, duration, status, flags, ambiguous or missing temperature");
}
int d0(void)
{
    if (!getenv("REPLY")) { negatives(); return 0; }
    assert(getenv("LD_PRELOAD") && !strcmp(getenv("LD_PRELOAD"),"/mnt/reply.so"));
    int fd=open("/tmp/smart01/dev/sdb",O_RDONLY|O_NOFOLLOW);
    struct stat st; struct reading r;
    assert(fd>=0 && !fstat(fd,&st) && S_ISREG(st.st_mode));
    enum storage_mode state=storage_check_power(fd,STORAGE_SAT16);
    if (state!=DISK_ACTIVE_OR_IDLE) return state==DISK_STANDBY?90:91;
    if (!read_data(fd,&r)) return 92;
    assert(r.temp==33 && r.status==247 && r.extended_min==361 && r.short_min==2);
    printf("DATA %u %u %u %u %u %u %u\n",r.temp,r.status,r.extended_min,r.short_min,r.offline,r.flags,r.caps);
    return close(fd);
}
