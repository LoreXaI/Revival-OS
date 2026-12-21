// SPDX-License-Identifier: GPL-2.0-only
/* QK synthetic scsi only, read-only even on the throwaway guest. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <scsi/sg.h>

static long long now(clockid_t clock)
{
	struct timespec t;
	if (clock_gettime(clock, &t)) exit(8);
	return (long long)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void snapshot(const char *label)
{
	char b[200];
	int fd = open("/proc/qk_first", O_RDONLY);
	int n = read(fd, b, sizeof b - 1);
	if (n < 1) exit(4);
	b[n] = 0;
	close(fd);
	printf("%s %s", label, b);
	fflush(stdout);
}

int main(void)
{
	const char *paths[] = {"/dev/sdd", "/dev/sdb", "/dev/sdc", "/dev/md0"};
	const char *labels[] = {"other", "first", "second", "raid"};
	unsigned char cmd[6] = {0x12, 0, 0, 0, 36, 0}, reply[36];
	sg_io_hdr_t hdr = {
		.interface_id = 'S', .cmd_len = sizeof cmd, .cmdp = cmd,
		.dxfer_direction = SG_DXFER_FROM_DEV, .dxfer_len = sizeof reply,
		.dxferp = reply, .timeout = 1000
	};
	void *buf;
	if (getpid()==1 || access("/qk.ko", F_OK) || access("/proc/qk_first", F_OK))
		return 1;
	if (posix_memalign(&buf, 4096, 4096)) return 2;
	snapshot("base");
	for (int i=0; i<4; i++) {
		int fd = open(paths[i], O_DIRECT | O_RDONLY);
		if (fd < 0) return 3;
		if (i == 1) {
			if (ioctl(fd, SG_IO, &hdr) < 0 || hdr.status || hdr.host_status ||
					hdr.driver_status || hdr.resid) return 5;
			snapshot("inquiry");
		}
		long long w = now(CLOCK_MONOTONIC), c = now(CLOCK_PROCESS_CPUTIME_ID);
		for (int j=0; j<(i ? 16 : 256); j++)
			if (pread(fd, buf, 4096, j*4096) != 4096) return 6;
		c = now(CLOCK_PROCESS_CPUTIME_ID)-c;
		w = now(CLOCK_MONOTONIC)-w;
		close(fd);
		snapshot(labels[i]);
		printf("time %s %lld %lld\n", labels[i], w, c);
		fflush(stdout);
	}
	free(buf);
	return 0;
}
