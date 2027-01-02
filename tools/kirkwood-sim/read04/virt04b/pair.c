// SPDX-License-Identifier: GPL-3.0-or-later
/* Disposable ARM926 guest only. Three contiguous, queued direct reads. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/aio_abi.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

#define SIZE (512 * 1024)
static unsigned char data[3][SIZE] __attribute__((aligned(4096)));

int main(void)
{
	aio_context_t ctx = 0;
	struct iocb cb[3] = {0}, *queue[] = {cb, cb+1, cb+2};
	struct io_event done[3];
	int fd = open("/dev/md0", O_RDONLY | O_DIRECT);
	if (fd < 0 || syscall(SYS_io_setup, 3, &ctx))
		return 2;
	memset(data, 0xee, sizeof(data));
	for (int i = 0; i < 3; i++) {
		cb[i].aio_fildes = fd;
		cb[i].aio_lio_opcode = IOCB_CMD_PREAD;
		cb[i].aio_buf = (unsigned long)data[i];
		cb[i].aio_nbytes = SIZE;
		cb[i].aio_offset = (31744 + 1024*i) * 512;
	}
	if (syscall(SYS_io_submit, ctx, 3, queue) != 3 ||
	    syscall(SYS_io_getevents, ctx, 3, 3, done, NULL) != 3 ||
	    done[2].res != SIZE || done[0].res != SIZE || done[1].res != SIZE ||
	    syscall(SYS_io_destroy, ctx) || close(fd))
		return 3;
	/* Only the first 4096 bytes of the second range hold the sentinel. */
	for (int j = 0; j < SIZE; j++)
		if (data[2][j] || data[0][j] || (j >= 4096 && data[1][j]))
			return 4;
	return write(1, data[1], 4096) == 4096 ? 0 : 5;
}
