#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <openssl/evp.h>

#include "af-alg-sha1.h"
#include "revival-cesa-sha1-stream.h"

enum { PAGE_BYTES = 4096, FIXTURE_BYTES = 40 * PAGE_BYTES };

static int check_digest(int transform, const unsigned char *data, size_t length,
                        size_t first, size_t second, int send_buffer)
{
    unsigned char expected[SHA1_BYTES], result[SHA1_BYTES];
    unsigned int expected_bytes;
    if (EVP_Digest(data, length, expected, &expected_bytes, EVP_sha1(), NULL) != 1 ||
        expected_bytes != sizeof(expected))
        return -1;

    int operation = accept4(transform, NULL, NULL, SOCK_CLOEXEC);
    if (operation < 0)
        return -1;

    struct revival_cesa_sha1_stream stream;
    int valid = (!send_buffer || setsockopt(operation, SOL_SOCKET, SO_SNDBUF, &send_buffer,
                                          sizeof(send_buffer)) == 0) &&
        revival_cesa_sha1_start(operation, &stream, length) == 0 &&
        revival_cesa_sha1_push(operation, &stream, data, first) == 0 &&
        revival_cesa_sha1_push(operation, &stream, NULL, 0) == 0 &&
        revival_cesa_sha1_push(operation, &stream, data + first, second) == 0 &&
        revival_cesa_sha1_push(operation, &stream, data + first + second, length - first - second) == 0 &&
        stream.remaining == 0 && af_alg_sha1_receive(operation, result) == 0 &&
        memcmp(expected, result, sizeof(result)) == 0;
    close(operation);
    return valid ? 0 : -1;
}

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "Usage: %s AF_ALG_SHA1_DRIVER\n", argv[0]);
        return 2;
    }
    int transform = af_alg_sha1_open(argv[1]);
    if (transform < 0) {
        perror(argv[1]);
        return 2;
    }

    unsigned char *fixture = aligned_alloc(PAGE_BYTES, FIXTURE_BYTES);
    if (!fixture) {
        close(transform);
        return 2;
    }
    for (size_t i = 0; i < FIXTURE_BYTES; ++i)
        fixture[i] = (unsigned char)(i * 53 + (i >> 7));

    const size_t offsets[] = {0, 1, 31, 32, 63, 64, PAGE_BYTES - 1};
    unsigned int cases = 0, failures = 0;
    for (size_t i = 0; i < sizeof(offsets) / sizeof(*offsets); ++i) {
        const unsigned char *data = fixture + offsets[i];
        for (size_t residue = 0; residue < REVIVAL_SHA1_BLOCK_BYTES; ++residue) {
            /* The short case finalizes in the carry buffer. The long one
             * crosses more than one kernel scatterlist window. */
            size_t short_bytes = REVIVAL_SHA1_BLOCK_BYTES + residue;
            size_t long_bytes = 32 * PAGE_BYTES + residue;
            int short_result = check_digest(transform, data, short_bytes, residue, 1, 0);
            int long_result = check_digest(transform, data, long_bytes, PAGE_BYTES + residue,
                                           19 * PAGE_BYTES - 3, 0);
            if (short_result || long_result) {
                fprintf(stderr, "Digest error at offset %zu, residue %zu\n", offsets[i], residue);
                failures += (short_result != 0) + (long_result != 0);
            }
            cases += 2;
        }
        if (check_digest(transform, data, 5 * PAGE_BYTES + 15, 73, 4 * PAGE_BYTES - 11, 4096) != 0)
            ++failures;
        ++cases;
    }
    if (check_digest(transform, fixture, 0, 0, 0, 0) != 0)
        ++failures;
    ++cases;

    free(fixture);
    close(transform);
    printf("driver=%s cases=%u failures=%u\n", argv[1], cases, failures);
    return failures != 0;
}
