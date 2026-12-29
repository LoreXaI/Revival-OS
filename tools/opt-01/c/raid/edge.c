// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

static unsigned char b[131072] __attribute__((aligned(4096)));
static unsigned char r[131072] __attribute__((aligned(4096)));
int main(int argc, char **argv)
{
	assert(argc==2);
	if (!strcmp(argv[1],"fault")) {
		int fd=open("/dev/md0",O_RDONLY|O_DIRECT);
		assert(fd>=0);
		memset(r,0xff,sizeof(r));
		assert(pread(fd,r,4096,16<<20)==4096 && !memcmp(b,r,4096));
		assert(!close(fd));
		puts("ORDINARY-OK");
		return 0;
	}
	assert(!strcmp(argv[1],"edge"));
	int fd=open("/dev/md0",O_RDWR|O_DIRECT);
	assert(fd>=0);
	for (int i=0;i<131072;i++) b[i]=(i*11+(i>>16)+1)&255;
	const unsigned off=(64<<20)-65536;
	assert(pwrite(fd,b,sizeof(b),off)==sizeof(b) && fsync(fd)==0);
	assert(pread(fd,r,sizeof(r),off)==sizeof(r) && !memcmp(b,r,sizeof(r)));
	assert(!close(fd));
	puts("BOUNDARY-OK");
	return 0;
}
