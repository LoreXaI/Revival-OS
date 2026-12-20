/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Independent caller of the object built WITHOUT OFFLINE_CHECKS.
 * Synthetic single 8 MiB READ. Only syscall counts may leave the test. */
#include "tx.h"
#include <nettle/ccm.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv)
{
    if (argc != 3 || (strcmp(argv[1], "nettle") && strcmp(argv[1], "host-aesni")))
        return 2;
    size_t b = !strcmp(argv[2], "32") ? 32768 : !strcmp(argv[2], "64") ? 65536 :
               !strcmp(argv[2], "96") ? 98304 : !strcmp(argv[2], "120") ? 122880 :
               !strcmp(argv[2], "128") ? 131072 : 0;
    if (!b)
        return 2;
    const uint8_t key[BLOCK] = {0x42};
    uint8_t *m = calloc(1, LIMIT), *ref = malloc(LIMIT + BLOCK);
    if (!m || !ref) {
        free(m);
        free(ref);
        return 1;
    }
    struct tx t = {.batch = b, .provider = !strcmp(argv[1], "nettle") ? NETTLE_FIXTURE : HOST_AESNI,
                   .length = LIMIT, .count = 3,
                   .v = {{m, 64}, {m + 64, 16}, {m + 80, LIMIT - 80}}};
    memcpy(t.tf, "\xfdSMB", 4);
    t.tf[20] = 0x37;
    t.tf[36] = 80;
    t.tf[38] = 128;
    t.tf[42] = 1;
    t.tf[44] = 42;
    memcpy(m, "\xfeSMB", 4);
    m[4] = 64;
    m[12] = 8;
    m[16] = 1;
    m[64] = 17;
    m[66] = 80;
    m[70] = 128;
    for (size_t i = 80; i < LIMIT; ++i)
        m[i] = i ^ (i >> 11);
    struct ccm_aes128_ctx ctx;
    ccm_aes128_set_key(&ctx, key);
    ccm_aes128_encrypt_message(&ctx, NONCE, t.tf + 20, AAD, t.tf + 20,
                               BLOCK, LIMIT + BLOCK, ref, m);
    size_t cbc = (LIMIT + 64 + b - 1) / b;
    size_t ecb = (LIMIT + 16 + b - 1) / b;
    size_t ops = t.provider == NETTLE_FIXTURE ? 0 : cbc + ecb;
    bool ok = tx_read(&t, key) == SEALED && atomic_load(&t.gate) == PUBLISHED &&
              !memcmp(m, ref, LIMIT) && !memcmp(t.tf + 4, ref + LIMIT, BLOCK) &&
              t.stats.cbc == cbc && t.stats.ecb == ecb && t.stats.wipe == b + 32 &&
              t.stats.accepts == ops && t.stats.sends == ops &&
              t.stats.receives == ops && t.stats.closes == (ops ? ops + 2 : 0);
    free(m);
    free(ref);
    return ok ? 0 : 1;
}
