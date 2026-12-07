/* Fixed-time NTP peer for the isolated QEMU test. */
#include <arpa/inet.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>

static void put_word(unsigned char *field, uint32_t value)
{
    uint32_t network = htonl(value);
    memcpy(field, &network, sizeof(network));
}

int main(void)
{
    const uint32_t ntp_epoch = UINT32_C(2208988800) + UINT32_C(1796000000);
    struct sockaddr_in address = {
        .sin_family = AF_INET,
        .sin_port = htons(123),
        .sin_addr.s_addr = inet_addr("10.0.2.15"),
    };
    struct timespec started, now;
    int listener = socket(AF_INET, SOCK_DGRAM, 0);
    if (listener < 0 || bind(listener, (struct sockaddr *)&address, sizeof(address)) != 0 ||
        clock_gettime(CLOCK_MONOTONIC, &started) != 0) {
        perror("NTP fixture setup");
        return 1;
    }
    for (;;) {
        unsigned char request[512];
        unsigned char reply[48] = {0x24, 2, 4, (unsigned char)-20};
        socklen_t size = sizeof(address);
        ssize_t count = recvfrom(listener, request, sizeof(request), 0,
                                 (struct sockaddr *)&address, &size);
        if (count < 0 || clock_gettime(CLOCK_MONOTONIC, &now) != 0) {
            perror("NTP fixture receive");
            return 1;
        }
        if (count < (ssize_t)sizeof(reply) || (request[0] & 7) != 3)
            continue;
        uint32_t seconds = ntp_epoch + (uint32_t)(now.tv_sec - started.tv_sec);
        uint32_t fraction = ((uint64_t)now.tv_nsec << 32) / UINT64_C(1000000000);
        put_word(reply + 8, 66);
        memcpy(reply + 12, "TEST", 4);
        put_word(reply + 16, ntp_epoch - 1);
        memcpy(reply + 24, request + 40, 8);
        put_word(reply + 32, seconds);
        put_word(reply + 36, fraction);
        memcpy(reply + 40, reply + 32, 8);
        if (sendto(listener, reply, sizeof(reply), 0, (struct sockaddr *)&address, size) != (ssize_t)sizeof(reply)) {
            perror("NTP fixture reply");
            return 1;
        }
    }
}
