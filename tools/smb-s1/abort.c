/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Drive cancellation after one modified lot. Real Samba must reject it. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include "abi.h"

int main(void)
{
    assert(!gnutls_global_init());
    uint8_t bytes[16] = {0x13}, tf[52] = "\xfdSMB", head[64] = "\xfeSMB";
    uint8_t body[16] = {17, 0, 80}, zero[64] = {0};
    struct smb2_signing_key k = {.blob = {bytes, sizeof(bytes)}, .cipher_algo_id = 1};
    size_t n = 1024*1024;
    uint8_t *data = malloc(n);
    assert(data);
    memset(data, 0xab, n);
    struct iovec v[] = {{tf, 52}, {head, 64}, {body, 16}, {data, n}};
    head[4] = 64;
    head[12] = 8;
    head[16] = 1;
    body[6] = 16;
    tf[20] = 1;
    NTSTATUS status = smb2_signing_encrypt_pdu(&k,v,4);
    assert(status.v && k.cipher_hnd && !memcmp(tf+4,zero,16));
    assert(!memcmp(head,zero,64) && !memcmp(body,zero,16));
    for (size_t i = 0; i < n; ++i)
        assert(!data[i]);
    gnutls_aead_cipher_deinit(k.cipher_hnd);
    free(data);
    gnutls_global_deinit();
}
