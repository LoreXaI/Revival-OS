/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test binary only, pinned r4 Samba objects and synthetic PDUs. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "abi.h"

static gnutls_realloc_function original;
static unsigned call, fail;

static void *reallocate(void *ptr, size_t n)
{
    if (++call == fail)
        return NULL;
    return original(ptr, n);
}

static void le32(uint8_t *p, size_t n)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = n >> (i*8);
}

enum kind { READ, PADDED, COMPOUND, SPLIT, CONTROL, GCM, CCM256 };

static void fixture(size_t len, enum kind form, unsigned fault)
{
    static unsigned serial;
    size_t pad = form == PADDED ? 7 : 0;
    uint8_t bytes[32] = {0x13, 0x37}, tf[52] = "\xfdSMB", head[64] = "\xfeSMB";
    uint8_t body[16] = {17, 0, 80}, next[64] = "\xfeSMB", info[4] = {4};
    struct smb2_signing_key k = {
        .blob = {bytes, form == CCM256 ? 32 : 16},
        .cipher_algo_id = form == GCM ? 2 : form == CCM256 ? 3 : 1,
    };
    uint8_t *data = malloc(len + 1 + pad);
    assert(data);
    struct iovec v[] = {{tf, 52}, {head, 64}, {body, 16}, {data+1, len+pad},
                        {next, 64}, {info, 4}};
    head[4] = next[4] = 64;
    head[12] = form == CONTROL ? 9 : 8;
    next[12] = 13;
    head[16] = next[16] = 1;
    le32(tf+20, ++serial);
    le32(body+4, len);
    for (size_t i = 0; i < len; ++i)
        data[i+1] = (uint8_t)(i + serial);
    memset(data+1+len, 0, pad);
    int count = 4;
    if (form == COMPOUND) {
        assert(!(len % 8));
        le32(head+20, 80+len);
        count = 6;
    }
    if (form == SPLIT) {
        v[3].iov_len = 13;
        v[4] = (struct iovec){data+14, len-13};
        count = 5;
    }
    size_t n = 80 + len + pad + (form == COMPOUND ? 68 : 0);
    uint8_t *plain = malloc(n), *ref = malloc(n+16);
    assert(plain && ref);
    size_t off = 0;
    for (int i = 1; i < count; ++i) {
        memcpy(plain+off, v[i].iov_base, v[i].iov_len);
        off += v[i].iov_len;
    }
    assert(off == n);
    original = gnutls_realloc;
    call = 0;
    fail = fault;
    gnutls_realloc = reallocate;
    NTSTATUS status = smb2_signing_encrypt_pdu(&k, v, count);
    gnutls_realloc = original;
    assert(k.cipher_hnd);
    if (fault) {
        uint8_t zero[16] = {0};
        assert(call == fault && status.v && !memcmp(tf+4, zero, 16));
    } else {
        size_t size = n + 16;
        uint8_t aad[32] = {0};
        le32(aad, serial);
        le32(aad+16, n);
        aad[22] = 1;
        assert(!status.v && !memcmp(aad, tf+20, 32));
        assert(!gnutls_aead_cipher_encrypt(k.cipher_hnd, aad, form == GCM ? 12 : 11, aad, 32, 16,
                                           plain, n, ref, &size));
        assert(size == n+16 && !memcmp(tf+4, ref+n, 16));
        off = 0;
        for (int i = 1; i < count; ++i) {
            assert(!memcmp(v[i].iov_base, ref+off, v[i].iov_len));
            off += v[i].iov_len;
        }
        assert(!smb2_signing_decrypt_pdu(&k, v, count).v);
    }
    off = 0;
    for (int i = 1; i < count; ++i) {
        assert(!memcmp(v[i].iov_base, plain+off, v[i].iov_len));
        off += v[i].iov_len;
    }
    gnutls_aead_cipher_deinit(k.cipher_hnd);
    free(ref);
    free(plain);
    free(data);
}

int main(void)
{
    assert(!gnutls_global_init());
    fixture(1, READ, 0);
    fixture(65536, READ, 0);
    fixture(122880, READ, 0);
    for (unsigned i = 131071; i <= 131073; ++i)
        fixture(i-80, READ, 0);
    for (unsigned i = 163839; i <= 163841; ++i)
        fixture(i-80, READ, 0);
    fixture(131073, PADDED, 0);
    fixture(131072, COMPOUND, 0);
    fixture(131072, SPLIT, 0);
    fixture(131072, CONTROL, 0);
    fixture(131072, GCM, 0);
    fixture(131072, CCM256, 0);
    fixture(8388609, READ, 0);
    for (unsigned i = 1; i <= 3; ++i)
        fixture(122880, READ, i);
    fixture(8388608, READ, 0);
    gnutls_global_deinit();
    puts("17 round trips and 3 allocator failures OK");
}
