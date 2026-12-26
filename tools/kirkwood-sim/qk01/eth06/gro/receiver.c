/* SPDX-License-Identifier: GPL-3.0-or-later */
/* QEMU VersatilePB only. Single disposable connection on the guest address. */
#include <arpa/inet.h>
#include <linux/ethtool.h>
#include <linux/sockios.h>
#include <linux/tcp.h>
#include <net/if.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { perror(#x); return 1; } } while (0)

static int gro(int fd, unsigned int command, unsigned int value)
{
    struct ethtool_value request = { .cmd = command, .data = value };
    struct ifreq iface = { .ifr_name = "eth0", .ifr_data = (void *)&request };
    if (ioctl(fd, SIOCETHTOOL, &iface) < 0)
        return -1;
    return request.data;
}

int main(int argc, char **argv)
{
    unsigned char buf[16384];
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    CHECK(fd >= 0);
    int current = gro(fd, ETHTOOL_GGRO, 0);
    CHECK(current == 0 || current == 1);
    if (argc == 1) {
        printf("FEATURE %d\n", current);
        return 0;
    }
    CHECK(argc == 3);
    int mode = atoi(argv[1]), port = atoi(argv[2]);
    CHECK((mode == 0 || mode == 1) && port >= 19000 && port <= 19009);
    CHECK(gro(fd, ETHTOOL_SGRO, mode) >= 0 && gro(fd, ETHTOOL_GGRO, 0) == mode);
    struct sockaddr_in local = { .sin_family = AF_INET, .sin_port = htons(port) };
    CHECK(inet_pton(AF_INET, "10.0.2.15", &local.sin_addr) == 1);
    CHECK(bind(fd, (void *)&local, sizeof(local)) == 0 && listen(fd, 1) == 0);
    alarm(20);
    int peer = accept(fd, NULL, NULL);
    CHECK(peer >= 0);
    size_t count = 0;
    ssize_t n;
    while ((n = read(peer, buf, sizeof(buf))) > 0) {
        for (ssize_t i = 0; i < n; ++i)
            CHECK(buf[i] == (unsigned char)(count + i));
        count += n;
    }
    CHECK(n == 0 && count == (8u << 20));
    struct tcp_info info = {0};
    socklen_t len = sizeof(info);
    CHECK(getsockopt(peer, IPPROTO_TCP, TCP_INFO, &info, &len) == 0);
    CHECK(len >= (socklen_t)((char *)(&info.tcpi_data_segs_in + 1) - (char *)&info));
    printf("DATA %u\n", info.tcpi_data_segs_in);
    CHECK(close(peer) == 0 && gro(fd, ETHTOOL_GGRO, 0) == mode);
    CHECK(gro(fd, ETHTOOL_SGRO, current) >= 0 && gro(fd, ETHTOOL_GGRO, 0) == current);
    printf("OK %d %d %zu\n", mode, current, count);
    return 0;
}
