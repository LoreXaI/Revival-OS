/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef REVIVAL_HEALTH_IDENTITY_H
#define REVIVAL_HEALTH_IDENTITY_H

#ifdef HEALTH_NETTLE
#include <nettle/sha2.h>
#include <stdbool.h>
#include <string.h>

/* member() validated the WWID. Hash the exact bytes, without newline or NUL,
 * so existing disks retain their event, SMART cache and failed-identity keys. */
static bool health_identity(const char *wwid, char id[static 65])
{
    static const char hex[] = "0123456789abcdef";
    uint8_t hash[SHA256_DIGEST_SIZE];
    struct sha256_ctx ctx;
    sha256_init(&ctx);
    sha256_update(&ctx, strlen(wwid), (const uint8_t *)wwid);
    sha256_digest(&ctx, sizeof(hash), hash);
    for (size_t i = 0; i < sizeof(hash); ++i) {
        id[2*i] = hex[hash[i] >> 4];
        id[2*i+1] = hex[hash[i] & 15];
    }
    id[64] = '\0';
    return true;
}
#endif
#endif
