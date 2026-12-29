// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <fcntl.h>
#include <time.h>
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <assert.h>

#define DOSE (8u<<20)
static unsigned char data[DOSE] __attribute__((aligned(4096)));
static unsigned char expected[DOSE] __attribute__((aligned(4096)));
static uint64_t pauses[2048];
static uint64_t ns(int id) {
	struct timespec t;
	assert(!clock_gettime(id,&t));
	return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static int cmp(const void *x,const void *y) {
	uint64_t a=*(const uint64_t *)x, b=*(const uint64_t *)y;
	return (a>b)-(a<b);
}
static uint64_t busy(void) {
	unsigned long u,n,s,i,w,h,soft;
	FILE *f=fopen("/proc/stat","r");
	assert(f && fscanf(f,"cpu %lu %lu %lu %lu %lu %lu %lu",&u,&n,&s,&i,&w,&h,&soft)==7);
	fclose(f);
	return u+n+s+h+soft;
}
static void run(int wr,int direct,int scatter,int serial) {
	const unsigned size=scatter?4096:131072, count=DOSE/size;
	int fd=open("/tmp/data/payload",(wr?O_RDWR:O_RDONLY)|(direct?O_DIRECT:0));
	assert(fd>=0);
	assert(!posix_fadvise(fd,0,DOSE,POSIX_FADV_DONTNEED));
	if (wr) {
		for(unsigned i=0;i<DOSE;i++) expected[i]^=0xff;
		memcpy(data,expected,DOSE);
	} else memset(data,0,DOSE);
	uint64_t tick=busy(), cpu=ns(CLOCK_PROCESS_CPUTIME_ID), start=ns(CLOCK_MONOTONIC);
	for(unsigned i=0;i<count;i++) {
		unsigned off=((scatter?i*773:i)%count)*size;
		uint64_t t=ns(CLOCK_MONOTONIC);
		ssize_t res=wr?pwrite(fd,data+off,size,off):pread(fd,data+off,size,off);
		pauses[i]=ns(CLOCK_MONOTONIC)-t;
		assert(res==(ssize_t)size);
	}
	uint64_t last=ns(CLOCK_MONOTONIC);
	if(wr) assert(!fsync(fd));
	uint64_t end=ns(CLOCK_MONOTONIC);
	cpu=ns(CLOCK_PROCESS_CPUTIME_ID)-cpu;
	tick=busy()-tick;
	assert(!close(fd));
	if(!wr) assert(!memcmp(expected,data,DOSE));
	qsort(pauses,count,sizeof(*pauses),cmp);
	printf("DOSE %d %d %d %d %u %llu %llu %llu %llu %llu %llu\n",
		serial,wr,direct,scatter,count,tick,cpu,end-start,end-last,
		pauses[(count*95+99)/100-1],pauses[count-1]);
}
static void snapshot(void) {
	char l[512];
	FILE *f=fopen("/proc/opt_io","r");
	if (!f) return;
	while (fgets(l,sizeof(l),f)) fputs(l,stdout);
	fclose(f);
}
int main(int argc,char **argv) {
	int fd=open("/mnt/payload",O_RDONLY), serial=0;
	assert(argc==2 && fd>=0 && read(fd,expected,DOSE)==DOSE && !close(fd));
	snapshot();
	int rounds=atoi(argv[1]);
	assert(rounds>0 && rounds%2==0);
	for(int j=0;j<rounds;j++)
		for(int k=0;k<4;k++) {
			int n=j%2 ? 3-k:k;
			for(int wr=1;wr>=0;wr--) {
				run(wr,n<2,n%2,serial++);
				snapshot();
			}
		}
	assert(!memcmp(expected,data,DOSE));
	return 0;
}
