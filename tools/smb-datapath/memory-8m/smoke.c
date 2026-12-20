/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Stub failure only. No library data or key material. */
#include <assert.h>
#include <errno.h>
#include <sys/uio.h>

int gnutls_aead_cipher_encryptv2(void *, const void *, size_t, const struct iovec *,
                                int, const struct iovec *, int, void *, size_t *);

#ifdef STUB
int gnutls_aead_cipher_encrypt(void *handle, const void *nonce, size_t nonce_len,
                               const void *auth, size_t auth_len, size_t tag_size,
                               const void *plain, size_t plain_len, void *out, size_t *out_len)
{
    assert(errno == EAGAIN && !handle && !nonce && nonce_len == 0 && !auth && auth_len == 0);
    assert(tag_size == 0 && !plain && plain_len == 32 && !out && !out_len);
    errno = EIO;
    return -77;
}

int gnutls_aead_cipher_encryptv2(void *h, const void *nonce, size_t nl, const struct iovec *a,
                                int ac, const struct iovec *v, int n, void *tag, size_t *tl)
{
    assert(errno == EINTR && n == 1 && ac == 0 && v);
    errno = EAGAIN;
    int rc = gnutls_aead_cipher_encrypt(h, nonce, nl, a, 0, 0, v->iov_base, v->iov_len, tag, tl);
    assert(rc == -77 && errno == EIO);
    errno = ENOMEM;
    return -91;
}
#else
int main(void)
{
    struct iovec v = {0, 32};
    for (int i = 0; i < 3; ++i) {
        errno = EINTR;
        int rc = gnutls_aead_cipher_encryptv2(0, 0, 0, 0, 0, &v, 1, 0, 0);
        assert(rc == -91 && errno == ENOMEM);
    }
    return 0;
}
#endif
