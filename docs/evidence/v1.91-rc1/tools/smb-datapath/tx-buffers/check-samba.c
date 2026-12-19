/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Real r4 libcli-smb-common on ARM, synthetic fixture only. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef FAULT_TEST
#define UNIT_TEST
#include "tx.c"
#else
#include "lab.h"
#endif

/* The following observer is linked into this single-threaded test executable
 * only. It never ships in the listener DSO. Track the three synthetic vectors
 * and GnuTLS's own realloc requests, not allocator-internal moves. */
static const struct iovec *watch;
static size_t read_bytes, written_bytes, sizes[16], calls;
static gnutls_realloc_function system_realloc;

void *observe_copy(void *dst, const void *src, size_t n) __asm__("memcpy");
void *observe_copy(void *dst, const void *src, size_t n)
{
    if (watch) {
        for (int i = 0; i < 3; ++i) {
            if (watch[i].iov_len != n)
                continue;
            if (watch[i].iov_base == src)
                read_bytes += n;
            if (watch[i].iov_base == dst)
                written_bytes += n;
        }
    }
    return memmove(dst, src, n);
}

static void *observe_realloc(void *old, size_t len)
{
    if (calls < sizeof(sizes) / sizeof(*sizes))
        sizes[calls++] = len;
    return system_realloc(old, len);
}

static void put32(uint8_t *p, uint32_t n)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = n >> (i*8);
}

static void check(size_t len, unsigned serial, int control)
{
    uint8_t bytes[16] = {0x42, 0x11, 0x77, 0x88};
    uint8_t tf[52] = "\xfdSMB", head[64] = "\xfeSMB", body[16] = {17,0,80};
    struct smb2_signing_key k = {.blob = {bytes, sizeof(bytes)}, .cipher_algo_id = 1};
    size_t n = len + 80, size = n + 16;
    uint8_t *plain = malloc(n), *ref = malloc(size), *data = malloc(len + 1);
    assert(plain && ref && data);
    struct iovec v[] = {{tf, 52}, {head, 64}, {body, 16}, {data+1, len}};
    head[4] = 64;
    head[12] = control ? 9 : 8;
    head[16] = 1;
    put32(body+4, len);
    put32(tf+20, serial);
    for (size_t j = 0; j < len; ++j)
        data[j+1] = (uint8_t)(j*31 + serial);
    memcpy(plain, head, 64);
    memcpy(plain+64, body, 16);
    memcpy(plain+80, data+1, len);

    uint8_t aad[32] = {0};
    put32(aad, serial);
    put32(aad+16, n);
    aad[22] = 1;
    if (len == 8388608) {
        system_realloc = gnutls_realloc;
        gnutls_realloc = observe_realloc;
        watch = v+1;
    }
    NTSTATUS status = smb2_signing_encrypt_pdu(&k, v, 4);
#ifdef FAULT_TEST
    if (fail_batch) {
        uint8_t zero[16] = {0};
        assert(status.v && !memcmp(tf+4, zero, 16));
        assert((!memcmp(head, plain, 64)) == (fail_batch == 1));
        assert(!active);
        gnutls_aead_cipher_deinit(k.cipher_hnd);
        free(data);
        free(ref);
        free(plain);
        return;
    }
#endif
    assert(!status.v);
    if (watch) {
        watch = NULL;
        gnutls_realloc = system_realloc;
        const char *mode = getenv("REVIVAL_SMB_TX");
        if (mode && !strncmp(mode, "stream", 6)) {
            assert(!read_bytes && !written_bytes && !calls);
        } else {
            assert(read_bytes == n && written_bytes == n && calls == 3);
            assert(sizes[0] == 32 && sizes[1] == n && sizes[2] == n+16);
        }
        printf("observed gather=%zu scatter=%zu realloc=", read_bytes, written_bytes);
        for (size_t j = 0; j < calls; ++j)
            printf("%zu ", sizes[j]);
        putchar('\n');
    }
    assert(k.cipher_hnd && !memcmp(tf+20, aad, 32));
    assert(!gnutls_aead_cipher_encrypt(k.cipher_hnd, aad, 11, aad, 32, 16,
                                     plain, n, ref, &size));
    assert(size == n+16 && !memcmp(tf+4, ref+n, 16));
    assert(!memcmp(head, ref, 64) && !memcmp(body, ref+64, 16));
    assert(!memcmp(data+1, ref+80, len));
    if (len == 131073) {
        tf[4] ^= 1;
        assert(smb2_signing_decrypt_pdu(&k, v, 4).v);
        tf[4] ^= 1;
        data[len] ^= 1;
        assert(smb2_signing_decrypt_pdu(&k, v, 4).v);
        data[len] ^= 1;
    }
    assert(!smb2_signing_decrypt_pdu(&k, v, 4).v);
    assert(!memcmp(head, plain, 64) && !memcmp(body, plain+64, 16));
    assert(!memcmp(data+1, plain+80, len));
    gnutls_aead_cipher_deinit(k.cipher_hnd);
    free(data);
    free(ref);
    free(plain);
}

int main(void)
{
    assert(!gnutls_global_init());
#ifdef FAULT_TEST
    assert(limit == 65536 && samba_tx);
    for (fail_batch = 1; fail_batch <= 3; ++fail_batch)
        check(131073, 10+fail_batch, 0);
    fail_batch = 0;
    puts("Samba returned 3 TX errors without committing tags");
#endif
    check(131072, 1, 1);
    check(131072-80, 2, 0);
    check(131072-79, 3, 0);
    check(131073, 4, 0);
    check(8388608, 5, 0);
    gnutls_global_deinit();
    puts("Samba ARM TX, reference CCM, RX and rejection OK");
    return 0;
}
