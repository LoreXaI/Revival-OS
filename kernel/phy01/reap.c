/* SPDX-License-Identifier: GPL-2.0 */
/* Stale reader on a disposable guest. No disk or transport operations. */
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdint.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"failure %d errno %d\n",__LINE__,errno); return 1; } } while (0)
int main(void)
{
    uint32_t req[4] = {16,0,65535,100}, h[16];
    int fd = open("/proc/phy01", O_RDWR|O_CLOEXEC);
    alarm(45);
    CHECK(fd >= 0 && write(fd,req,16) == 16);
    sleep(1);
    CHECK(read(fd,h,32) == 32 && h[7] == 2 && h[4] == 65535);
    sleep(31);
    CHECK(read(fd,h,32) < 0 && errno == ENODATA);
    CHECK(open("/proc/phy01",O_RDWR) < 0 && errno == EBUSY);
    CHECK(close(fd) == 0);
    fd = open("/proc/phy01",O_RDWR);
    CHECK(fd >= 0 && read(fd,h,32) < 0 && errno == ENODATA && close(fd) == 0);
    puts("PASS reap");
    return 0;
}
