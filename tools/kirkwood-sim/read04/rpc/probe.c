// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <time.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/uio.h>
#include <sys/sysmacros.h>
#include <sys/stat.h>
#define M (1u<<20)
#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)
static unsigned buf[32*M/4], ref[M/4];

static unsigned long long ns(void)
{
	struct timespec t;
	if(clock_gettime(CLOCK_MONOTONIC, &t))
		exit(2);
	return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

int main(int argc, char **argv)
{
	char cmd[1024];
	int proc = open("/proc/cmdline", O_RDONLY);
	CHECK(proc>=0);
	ssize_t n = read(proc, cmd, sizeof(cmd)-1);
	CHECK(n>0);
	cmd[n] = 0;
	CHECK(strstr(cmd, "opt01.synthetic=1") && !close(proc));
	CHECK(argc == 5);
	int seed = !strcmp(argv[1],"seed");
	unsigned size = atoi(argv[3])*1024u;
	unsigned base = atoi(argv[4])*M;
	unsigned length = getenv("FULL") ? 264u : 32u;
	if (seed && base)
		length++;
	CHECK(size && size<=M && M%size==0);
	int fd = open(argv[2],seed ? O_CREAT|O_EXCL|O_WRONLY : O_RDONLY,0644);
	CHECK(fd>=0);
	if (!seed) {
		struct stat st;
		CHECK(!fstat(fd,&st));
		printf("BDI %u:%u\n",major(st.st_dev),minor(st.st_dev));
		if (!strcmp(argv[1],"seq"))
			CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_SEQUENTIAL));
	}
	unsigned long long elapsed = 0;
	for (unsigned first=0; first<length; first+=32) {
		unsigned count = length-first > 32 ? 32 : length-first;
		if (!seed) {
			memset(buf,0,count*M);
			unsigned long long t = ns();
			for (unsigned j=0;j<count*M;j+=size) {
				struct iovec v = { (char *)buf+j, size };
				ssize_t got = !strcmp(argv[1],"read") ? readv(fd,&v,1) :
					preadv(fd,&v,1,base+first*M+j);
				CHECK(got==(ssize_t)size);
			}
			elapsed += ns()-t;
		}
		for (unsigned i=first; i<first+count; i++) {
			for (unsigned j=0; j<M/4; j++)
				ref[j]=((i*(M/4)+j)*2654435761u)^0x5aa5c39eu;
			if (seed)
				CHECK(pwrite(fd,ref,M,base+i*M)==M);
			else
				CHECK(!memcmp(buf+(i-first)*(M/4),ref,M));
		}
	}
	printf("TIME %llu\n",elapsed);
	CHECK(!close(fd));
	return 0;
}
