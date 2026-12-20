/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test only. Pipe synthetic results to the independent verifier, never to a log. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
#include "stream.h"

enum { TAG = 16, MAX = 8388608 + 80 };
static void run(gnutls_aead_cipher_hd_t h, uint8_t key[16], unsigned id, size_t n, size_t limit)
{
    uint8_t aad[32] = {0}, tag[TAG], *buffer = malloc(n+2), *ref = malloc(n+TAG);
    assert(buffer && ref);
    uint8_t *p = buffer + 1;
    buffer[0] = p[n] = 0x5a;
    aad[0] = id;
    for (unsigned j = 0; j < 4; ++j) aad[16+j] = n >> (8*j);
    aad[22] = 1;
    for (size_t j = 0; j < n; ++j) p[j] = j + id;
    size_t written = n+TAG;
    assert(!gnutls_aead_cipher_encrypt(h, aad, 11, aad, 32, TAG, p, n, ref, &written));
    assert(written == n + TAG);

    const size_t edges[] = {1, 15, 16, 16, 17, 64, 80, limit-1, limit+1, n};
    struct iovec v[sizeof(edges)/sizeof(*edges)];
    size_t pos = 0, count = 0;
    for (size_t j = 0; j < sizeof(edges)/sizeof(*edges); ++j) {
        size_t end = n < edges[j] ? n : edges[j];
        v[count++] = (struct iovec){end == pos ? NULL : p+pos, end-pos};
        pos = end;
    }
    struct metrics m = {0};
    assert(!stream(key, aad, aad, v, count, n, limit, tag, &m));
    assert(m.batches == (n+limit-1)/limit && !memcmp(ref, p, n));
    assert(!memcmp(ref+n, tag, TAG) && buffer[0] == 0x5a && p[n] == 0x5a);
    assert(fwrite(p, 1, n, stdout) == n && fwrite(tag, 1, TAG, stdout) == TAG);
    free(buffer);
    free(ref);
}

int main(void)
{
    struct stat s;
    assert(!fstat(STDOUT_FILENO, &s) && S_ISFIFO(s.st_mode));
    assert(!getenv("REVIVAL_CCM_LAB") && !gnutls_global_init());
    uint8_t key[16] = {1};
    gnutls_datum_t k = {key, sizeof(key)};
    gnutls_aead_cipher_hd_t h;
    assert(!gnutls_aead_cipher_init(&h, GNUTLS_CIPHER_AES_128_CCM, &k));
    unsigned id = 0;
    size_t n, limit, previous = 0;
    while (scanf("%zu %zu", &n, &limit) == 2) {
        ++id;
        assert(id < 256 && n <= MAX && limit >= 32768 && limit <= 131072);
        if (previous && previous != limit) {
            key[0]++;
            assert(!gnutls_aead_cipher_set_key(h, &k));
        }
        run(h, key, id, n, limit);
        previous = limit;
    }
    assert(feof(stdin) && id && !fflush(stdout));
    gnutls_aead_cipher_deinit(h);
    gnutls_global_deinit();
}
