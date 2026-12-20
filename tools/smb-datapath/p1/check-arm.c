/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Real pinned Samba encrypt/decrypt, distinct synthetic handle per response.
 * Observer in this single-threaded test executable only. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lab.h"

static gnutls_realloc_function original;
static unsigned calls;
static size_t sizes[4];

static void *observe(void *old, size_t n)
{
    assert(calls < 4);
    sizes[calls++] = n;
    return original(old, n);
}

static void put(uint8_t *p, size_t n)
{
    for (unsigned i = 0; i < 4; i++)
        p[i] = n >> (i*8);
}

enum shape { READ, CONTROL, PAD, COMPOUND, SPLIT };

static void fixture(size_t d, enum shape shape)
{
    static unsigned serial;
    size_t n = d+80, len = n+16;
    uint8_t bytes[16] = {0x13}, tf[52] = "\xfdSMB", head[64] = "\xfeSMB";
    uint8_t body[16] = {17,0,80};
    uint8_t *raw = malloc(d+2), *plain = malloc(n), *ref = malloc(len);
    assert(raw && plain && ref);
    raw[0] = raw[d+1] = 0x55;
    uint8_t *data = raw+1;
    struct smb2_signing_key k = {.blob = {bytes, sizeof(bytes)}, .cipher_algo_id = 1};
    struct iovec v[] = {{tf,52},{head,64},{body,16},{data,d},{NULL,0}};
    int count = 4;
    put(tf+20, ++serial);
    bytes[1] = serial;
    head[4] = 64;
    head[12] = shape == CONTROL ? 9 : 8;
    head[16] = 1;
    if (shape == COMPOUND)
        put(head+20, 80);
    if (shape == SPLIT) {
        v[3].iov_len = 2;
        v[4] = (struct iovec){data+2,d-2};
        count++;
    }
    put(body+4, d-(shape == PAD));
    for (size_t i = 0; i < d; ++i)
        data[i] = (uint8_t)(i + serial);
    memcpy(plain, head, 64);
    memcpy(plain+64, body, 16);
    memcpy(plain+80, data, d);
    original = gnutls_realloc;
    calls = 0;
    gnutls_realloc = observe;
    NTSTATUS status = smb2_signing_encrypt_pdu(&k, v, count);
    gnutls_realloc = original;
    assert(!status.v && k.cipher_hnd);
    int reuse = !strcmp(getenv("REVIVAL_SMB_P1"), "reuse") &&
                shape == READ && d && d <= 122880;
    assert(calls == (reuse ? 1u : 3u) && sizes[0] == 32);
    if (!reuse)
        assert(sizes[1] == n && sizes[2] == n+16);
    assert(!gnutls_aead_cipher_encrypt(k.cipher_hnd, tf+20, 11, tf+20, 32, 16,
                                       plain, n, ref, &len));
    assert(len == n+16 && !memcmp(tf+4, ref+n, 16));
    assert(!memcmp(head, ref, 64) && !memcmp(body, ref+64, 16));
    assert(!memcmp(data, ref+80, d));
    tf[4] ^= 1;
    assert(smb2_signing_decrypt_pdu(&k, v, count).v);
    tf[4] ^= 1;
    assert(!smb2_signing_decrypt_pdu(&k, v, count).v);
    assert(!memcmp(head, plain, 64) && !memcmp(body, plain+64, 16));
    assert(!memcmp(data, plain+80, d) && raw[0] == 0x55 && raw[d+1] == 0x55);
    gnutls_aead_cipher_deinit(k.cipher_hnd);
    free(ref);
    free(plain);
    free(raw);
}

int main(void)
{
    assert(!gnutls_global_init());
    size_t sizes[] = {122880,1,15,16,17,65536,122879,122880,122881,
                      131071-80,131072-80,131073-80};
    for (size_t i = 0; i < sizeof(sizes)/sizeof(*sizes); i++)
        fixture(sizes[i], READ);
    for (enum shape s = CONTROL; s <= SPLIT; s++)
        fixture(65536, s);
    gnutls_global_deinit();
    puts("16 ARM926 responses, distinct keys, realloc sizes, tag and RX OK");
}
