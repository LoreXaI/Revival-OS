// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <unistd.h>
#define M (1u<<20)
#define K (M/8)
#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)
static unsigned char ref[8*M], buf[K];

int main(int argc, char **argv)
{
	int fd, f, net, pipe, s[2], pattern;
	unsigned seen[160] = {0};
	CHECK(argc == 3);
	net = !strcmp(argv[1],"nfs");
	pipe = !strcmp(argv[1],"drain");
	pattern = atoi(argv[2]);
	f = open("/mnt/payload",O_RDONLY);
	CHECK(f >= 0 && read(f,ref,sizeof(ref)) == sizeof(ref) && !close(f));
	fd = open(net ? "/tmp/nfs-read/big" : "/tmp/data/big",O_RDONLY);
	CHECK(fd >= 0);
	if (net)
		CHECK(!posix_fadvise(fd,0,0,POSIX_FADV_RANDOM));
	if (pipe)
		CHECK(!socketpair(AF_UNIX,SOCK_STREAM,0,s));
	for (unsigned j = 0; j < 160; j++) {
		unsigned i = j;
		unsigned target = pattern==4 ? 133 : 79;
		if (pattern==1 || pattern==4) {
			if (j==target) i++;
			if (j==target+1) i--;
		}
		if (pattern==2 && j>=target)
			i = j==159 ? target : j+1;
		if (pattern==3 && j>=target && j<=target+2)
			i = j==target ? target+2 : j-1;
		if (pattern==5 && (j==17 || j==79)) i++;
		if (pattern==5 && (j==18 || j==80)) i--;
		CHECK(i<160 && !seen[i]++);
		off_t offset = i*K;
		if (pipe) {
			CHECK(sendfile(s[0],fd,&offset,K)==K);
			CHECK(recv(s[1],buf,K,MSG_WAITALL)==K);
		} else {
			CHECK(pread(fd,buf,K,offset)==K);
		}
		CHECK(!memcmp(buf,ref+(i*K)%sizeof(ref),K));
	}
	CHECK(!close(fd));
	if (pipe) CHECK(!close(s[0]) && !close(s[1]));
	puts("DATA-OK 20971520");
	return 0;
}
