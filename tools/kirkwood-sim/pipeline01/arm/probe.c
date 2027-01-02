// SPDX-License-Identifier: GPL-3.0-or-later
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/sendfile.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define M (1u<<20)
#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)
static unsigned char ref[8*M], buf[M/4];
struct edge { unsigned long long before, after; unsigned pos; int pend; };

static unsigned long long now(void)
{
	struct timespec t;
	if (clock_gettime(CLOCK_MONOTONIC, &t))
		exit(2);
	return t.tv_sec * 1000000000ULL + t.tv_nsec;
}

int main(int argc, char **argv)
{
	struct edge edges[32];
	int fd, f, s[2] = {-1,-1}, peer, lag, size = 2*M, count = 0;
	unsigned len, consumed = 0, pos = 0;
	CHECK(argc == 3);
	len = 1024u * atoi(argv[2]);
	CHECK(len == M/8 || len == M/4);
	lag = !strcmp(argv[1],"queue") ? M/2 : 0;
	peer = lag || !strcmp(argv[1],"drain");
	f = open("/mnt/payload",O_RDONLY);
	CHECK(f >= 0 && read(f,ref,sizeof(ref)) == sizeof(ref) && !close(f));
	fd = open(!strcmp(argv[1],"nfs") ? "/tmp/nfs-read/big" : "/tmp/data/big",O_RDONLY);
	CHECK(fd >= 0);
	if (peer) {
		CHECK(!socketpair(AF_UNIX,SOCK_STREAM,0,s));
		CHECK(!setsockopt(s[0],SOL_SOCKET,SO_SNDBUF,&size,sizeof(size)));
		CHECK(fcntl(s[0],F_SETFL,O_NONBLOCK) == 0);
	}
	while (pos < 20*M) {
		int pending = 0;
		if (peer)
			CHECK(!ioctl(s[1],FIONREAD,&pending) && (unsigned)pending == pos - consumed);
		unsigned long long t = now();
		ssize_t ret = peer ? sendfile(s[0],fd,NULL,len) : read(fd,buf,len);
		CHECK(ret == (ssize_t)len);
		if (pos >= 15*M && pos < 19*M)
			edges[count++] = (struct edge){t,now(),pos/4096,pending};
		if (!peer)
			CHECK(!memcmp(buf,ref+pos%sizeof(ref),len));
		pos += len;
		while (peer && (pos - consumed > (unsigned)lag || (pos==20*M && consumed<pos))) {
			CHECK(recv(s[1],buf,len,MSG_WAITALL) == (ssize_t)len);
			CHECK(!memcmp(buf,ref+consumed%sizeof(ref),len));
			consumed += len;
		}
	}
	CHECK(!close(fd));
	if (peer)
		CHECK(!close(s[0]) && !close(s[1]));
	for (int i=0; i<count; i++)
		printf("EDGE %llu %llu %u %d\n",edges[i].before,edges[i].after,edges[i].pos,edges[i].pend);
	puts("DATA-OK 20971520");
	return 0;
}
