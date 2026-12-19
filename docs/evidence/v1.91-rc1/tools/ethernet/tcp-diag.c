/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Sample TCP_INFO for one peer and service port without capturing packets. */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <linux/inet_diag.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <linux/sock_diag.h>
#include <linux/tcp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static int sample(int fd, unsigned int seq, int port, int peer_port,
                  struct in_addr peer)
{
    struct {
        struct nlmsghdr hdr;
        struct inet_diag_req_v2 req;
    } request = {
        .hdr = {
            .nlmsg_len = NLMSG_LENGTH(sizeof(struct inet_diag_req_v2)),
            .nlmsg_type = SOCK_DIAG_BY_FAMILY,
            .nlmsg_flags = NLM_F_REQUEST | NLM_F_DUMP,
            .nlmsg_seq = seq,
        },
        .req = {
            .sdiag_family = AF_INET,
            .sdiag_protocol = IPPROTO_TCP,
            .idiag_ext = 1 << (INET_DIAG_INFO - 1),
            .idiag_states = 1 << 1, /* TCP_ESTABLISHED */
        },
    };
    union {
        struct nlmsghdr hdr;
        unsigned char bytes[16384];
    } buffer;
    struct timespec now;

    if (clock_gettime(CLOCK_MONOTONIC, &now) ||
        send(fd, &request, sizeof(request), 0) != sizeof(request))
        return -1;

    printf("sample,%lld\n", (long long)now.tv_sec * 1000000 + now.tv_nsec / 1000);
    for (;;) {
        struct nlmsghdr *hdr;
        int n = recv(fd, buffer.bytes, sizeof(buffer.bytes), 0);

        if (n <= 0)
            return -1;
        for (hdr = &buffer.hdr; NLMSG_OK(hdr, n); hdr = NLMSG_NEXT(hdr, n)) {
            const struct inet_diag_msg *msg;
            struct rtattr *attr;
            int attrs;

            if (hdr->nlmsg_seq != seq)
                continue;
            if (hdr->nlmsg_type == NLMSG_DONE)
                return (hdr->nlmsg_flags & NLM_F_DUMP_INTR) ? -1 : 0;
            if (hdr->nlmsg_type == NLMSG_ERROR)
                return -1;
            if (hdr->nlmsg_type != SOCK_DIAG_BY_FAMILY ||
                NLMSG_PAYLOAD(hdr, 0) < sizeof(*msg))
                continue;
            msg = NLMSG_DATA(hdr);
            if (msg->id.idiag_dst[0] != peer.s_addr ||
                ntohs(peer_port ? msg->id.idiag_dport : msg->id.idiag_sport) != port)
                continue;
            attrs = NLMSG_PAYLOAD(hdr, sizeof(*msg));
            for (attr = (void *)(msg + 1); RTA_OK(attr, attrs);
                 attr = RTA_NEXT(attr, attrs)) {
                struct tcp_info info = {};
                size_t len = RTA_PAYLOAD(attr);

                if (attr->rta_type != INET_DIAG_INFO ||
                    len < offsetof(struct tcp_info, tcpi_bytes_retrans) +
                          sizeof(info.tcpi_bytes_retrans))
                    continue;
                memcpy(&info, RTA_DATA(attr), len < sizeof(info) ? len : sizeof(info));
                printf("tcp,%08x%08x,%u,%u,%llu,%llu,%llu,%llu,%u\n",
                       msg->id.idiag_cookie[0], msg->id.idiag_cookie[1],
                       msg->idiag_wqueue, info.tcpi_notsent_bytes,
                       (unsigned long long)info.tcpi_bytes_sent,
                       (unsigned long long)info.tcpi_bytes_acked,
                       (unsigned long long)info.tcpi_bytes_received,
                       (unsigned long long)info.tcpi_bytes_retrans,
                       info.tcpi_total_retrans);
            }
        }
        if (n)
            return -1;
    }
}

static int positive(const char *arg)
{
    char *end;
    long value = strtol(arg, &end, 10);

    return *arg && !*end && value > 0 && value <= 65535 ? (int)value : 0;
}

int main(int argc, char **argv)
{
    const struct sockaddr_nl kernel = { .nl_family = AF_NETLINK };
    const struct timeval timeout = { .tv_sec = 2 };
    struct in_addr peer;
    int port, count, interval, fd, peer_port;

    if (argc != 6 || (strcmp(argv[1], "local") && strcmp(argv[1], "peer")) ||
        !(port = positive(argv[2])) || inet_pton(AF_INET, argv[3], &peer) != 1 ||
        !(count = positive(argv[4])) || !(interval = positive(argv[5]))) {
        fprintf(stderr, "Usage: %s local|peer PORT PEER_IPV4 COUNT INTERVAL_MS\n", argv[0]);
        return 2;
    }
    peer_port = !strcmp(argv[1], "peer");
    fd = socket(AF_NETLINK, SOCK_RAW, NETLINK_SOCK_DIAG);
    if (fd < 0 ||
        connect(fd, (const struct sockaddr *)&kernel, sizeof(kernel)) ||
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout))) {
        perror("TCP diagnostics setup");
        return 1;
    }
    for (unsigned int seq = 1; seq <= (unsigned int)count; seq++) {
        struct timespec pause = { .tv_sec = interval / 1000,
                                  .tv_nsec = (interval % 1000) * 1000000L };

        if (sample(fd, seq, port, peer_port, peer)) {
            fprintf(stderr, "TCP diagnostics reply failed\n");
            close(fd);
            return 1;
        }
        if (fflush(stdout) == EOF) {
            close(fd);
            return 1;
        }
        while (nanosleep(&pause, &pause) && errno == EINTR)
            ;
    }
    close(fd);
    return 0;
}
