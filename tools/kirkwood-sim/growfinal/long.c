// SPDX-License-Identifier: GPL-3.0-or-later
/* Disposable guest only. Fixed NFS READ size. Held-out 264 MiB > guest RAM. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <sys/resource.h>
#define M (1u<<20)
#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)
static unsigned char ref[8*M], buf[M/4];
static unsigned long long now(void)
{
	struct timespec t;
	if(clock_gettime(CLOCK_MONOTONIC,&t)) exit(2);
	return t.tv_sec*1000000000ULL+t.tv_nsec;
}
int main(int argc,char **argv)
{
	unsigned long long edge[265],start;
	struct rusage ru;
	CHECK(argc==3);
	unsigned chunk=1024u*atoi(argv[2]);
	CHECK(chunk==M/8 || chunk==M/4);
	int f=open("/mnt/payload",O_RDONLY);
	CHECK(f>=0 && read(f,ref,sizeof(ref))==sizeof(ref) && !close(f));
	int net=strcmp(argv[1],"disk")!=0;
	int small=!strcmp(argv[1],"exact");
	int swap=!strcmp(argv[1],"swap");
	unsigned size=small ? 20 : 264;
	int fd=open(net ? "/tmp/nfs-read/big" : "/tmp/data/big",O_RDONLY);
	CHECK(fd>=0);
	if (net) CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
	edge[0]=start=now();
	for (unsigned j=0;j<size*M/chunk;j++) {
		unsigned i=swap && (j==79 || j==80) ? 159-j : j;
		unsigned off=i*chunk, end=(j+1)*chunk;
		CHECK(pread(fd,buf,chunk,off)==(ssize_t)chunk);
		CHECK(!memcmp(buf,ref+off%sizeof(ref),chunk));
		if (!(end%M)) edge[end/M]=now();
	}
	CHECK(!close(fd) && !getrusage(RUSAGE_SELF,&ru));
	printf("COST %llu %llu\n",edge[size]-start,
		1000000ULL*(ru.ru_utime.tv_sec+ru.ru_stime.tv_sec)+
		ru.ru_utime.tv_usec+ru.ru_stime.tv_usec);
	for(unsigned j=1;j<=size;j++) printf("GAP %llu\n",edge[j]-edge[j-1]);
	printf("DATA-OK %u\n",size*M);
	return 0;
}
