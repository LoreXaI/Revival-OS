/* Laboratory probe using public test data. Never link this into Samba. */
#define _GNU_SOURCE
#include <errno.h>
#include <gnutls/crypto.h>
#include <linux/if_alg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { BLOCK = 16, NONCE = 11, AAD = 32, MAX_PAYLOAD = 128 * 1024 };
enum { TRANSPORT_FAILURE = -1, AUTHENTICATION_FAILURE = 1 };

struct cipher_pair {
    int ecb;
    int cbc;
};

static unsigned char stream[MAX_PAYLOAD + BLOCK];
static unsigned char mac_input[MAX_PAYLOAD + AAD + 2 * BLOCK];
static unsigned char private_plain[MAX_PAYLOAD];
static unsigned char plain[MAX_PAYLOAD];
static unsigned char opened[MAX_PAYLOAD];
static unsigned char reference[MAX_PAYLOAD + BLOCK];
static unsigned char sealed[MAX_PAYLOAD + BLOCK];

static void check(int condition, const char *test)
{
    if (!condition) {
        fprintf(stderr, "FAIL %s\n", test);
        exit(EXIT_FAILURE);
    }
}

static int open_transform(const char *driver, const unsigned char key[BLOCK])
{
    struct sockaddr_alg address = {.salg_family = AF_ALG, .salg_type = "skcipher"};
    size_t length = strlen(driver);
    check(length > 0 && length < sizeof(address.salg_name), "driver name length");
    memcpy(address.salg_name, driver, length + 1);
    int fd = socket(AF_ALG, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
    if (fd < 0 || bind(fd, (const struct sockaddr *)&address, sizeof(address)) < 0 ||
        setsockopt(fd, SOL_ALG, ALG_SET_KEY, key, BLOCK) < 0) {
        fprintf(stderr, "%s: %s\n", driver, strerror(errno));
        exit(EXIT_FAILURE);
    }
    return fd;
}

static int encrypt_blocks(int transform, unsigned char *blocks, size_t bytes, int cbc)
{
    int operation = accept4(transform, NULL, NULL, SOCK_CLOEXEC);
    if (operation < 0)
        return TRANSPORT_FAILURE;

    struct iovec data = {.iov_base = blocks, .iov_len = bytes};
    enum { IV_DATA = sizeof(struct af_alg_iv) + BLOCK };
    union {
        struct cmsghdr align;
        unsigned char bytes[CMSG_SPACE(sizeof(uint32_t)) + CMSG_SPACE(IV_DATA)];
    } control = {0};
    struct msghdr request = {
        .msg_iov = &data, .msg_iovlen = 1, .msg_control = control.bytes,
        .msg_controllen = CMSG_SPACE(sizeof(uint32_t)) + (cbc ? CMSG_SPACE(IV_DATA) : 0),
    };
    struct cmsghdr *header = CMSG_FIRSTHDR(&request);
    header->cmsg_level = SOL_ALG;
    header->cmsg_type = ALG_SET_OP;
    header->cmsg_len = CMSG_LEN(sizeof(uint32_t));
    uint32_t encrypt = ALG_OP_ENCRYPT;
    memcpy(CMSG_DATA(header), &encrypt, sizeof(encrypt));
    if (cbc) {
        header = CMSG_NXTHDR(&request, header);
        header->cmsg_level = SOL_ALG;
        header->cmsg_type = ALG_SET_IV;
        header->cmsg_len = CMSG_LEN(IV_DATA);
        uint32_t iv_size = BLOCK;
        memcpy(CMSG_DATA(header), &iv_size, sizeof(iv_size));
        /* The rest of this IV remains zero for the CCM CBC-MAC. */
    }

    /* The cap keeps this comfortably under the usual Linux send buffer. A
       partial message is discarded by closing this per-message socket. */
    int ok = sendmsg(operation, &request, 0) == (ssize_t)bytes &&
             recv(operation, blocks, bytes, MSG_WAITALL) == (ssize_t)bytes;
    close(operation);
    return ok ? 0 : TRANSPORT_FAILURE;
}

static void put_u32(unsigned char dst[4], uint32_t value)
{
    dst[0] = value >> 24;
    dst[1] = value >> 16;
    dst[2] = value >> 8;
    dst[3] = value;
}

static size_t block_round(size_t length)
{
    return (length + BLOCK - 1) & ~(size_t)(BLOCK - 1);
}

/* This accepts only the SMB fixture profile: L=4, T=16, AAD=32 B. */
static int ccm_mac(const struct cipher_pair *pair, const unsigned char nonce[NONCE],
                   const unsigned char aad[AAD],
                   const unsigned char *message, size_t length,
                   unsigned char tag[BLOCK])
{
    size_t aad_blocks = block_round(2 + AAD);
    size_t padded = BLOCK + aad_blocks + block_round(length);
    mac_input[0] = 0x7b; /* Adata=1, (16-2)/2 in bits 5..3, L-1=3. */
    memcpy(mac_input + 1, nonce, NONCE);
    put_u32(mac_input + 1 + NONCE, length);
    mac_input[BLOCK] = 0;
    mac_input[BLOCK + 1] = AAD;
    memcpy(mac_input + BLOCK + 2, aad, AAD);
    memset(mac_input + BLOCK + 2 + AAD, 0, aad_blocks - 2 - AAD);
    unsigned char *body = mac_input + BLOCK + aad_blocks;
    memcpy(body, message, length);
    memset(body + length, 0, block_round(length) - length);
    int status = encrypt_blocks(pair->cbc, mac_input, padded, 1);
    if (!status)
        memcpy(tag, mac_input + padded - BLOCK, BLOCK);
    gnutls_memset(mac_input, 0, padded);
    return status;
}

static int ccm_stream(const struct cipher_pair *pair, const unsigned char nonce[NONCE],
                      size_t length)
{
    size_t padded = BLOCK + block_round(length);
    for (size_t offset = 0; offset < padded; offset += BLOCK) {
        stream[offset] = 3;
        memcpy(stream + offset + 1, nonce, NONCE);
        put_u32(stream + offset + 1 + NONCE, offset / BLOCK);
    }
    return encrypt_blocks(pair->ecb, stream, padded, 0);
}

static int seal(const struct cipher_pair *pair, const unsigned char nonce[NONCE],
                const unsigned char aad[AAD],
                const unsigned char *input, size_t length, unsigned char *output)
{
    unsigned char tag[BLOCK] = {0};
    int status = ccm_mac(pair, nonce, aad, input, length, tag);
    if (!status)
        status = ccm_stream(pair, nonce, length);
    if (!status) {
        for (size_t i = 0; i < length; i++)
            output[i] = input[i] ^ stream[BLOCK + i];
        for (size_t i = 0; i < BLOCK; i++)
            output[length + i] = tag[i] ^ stream[i];
    }
    gnutls_memset(tag, 0, sizeof(tag));
    gnutls_memset(stream, 0, BLOCK + block_round(length));
    return status;
}

static int open_and_verify(const struct cipher_pair *pair, const unsigned char nonce[NONCE],
                           const unsigned char aad[AAD],
                           const unsigned char *input, size_t length, unsigned char *output)
{
    unsigned char tag[BLOCK] = {0};
    int status = ccm_stream(pair, nonce, length);
    if (!status) {
        for (size_t i = 0; i < length; i++)
            private_plain[i] = input[i] ^ stream[BLOCK + i];
        status = ccm_mac(pair, nonce, aad, private_plain, length, tag);
    }
    if (!status) {
        for (size_t i = 0; i < BLOCK; i++)
            tag[i] ^= stream[i];
        status = gnutls_memcmp(tag, input + length, BLOCK) ? AUTHENTICATION_FAILURE : 0;
        if (!status)
            memcpy(output, private_plain, length);
    }
    gnutls_memset(tag, 0, sizeof(tag));
    gnutls_memset(stream, 0, BLOCK + block_round(length));
    gnutls_memset(private_plain, 0, length);
    return status;
}

static void smb_aad(unsigned char aad[AAD], const unsigned char nonce[NONCE], size_t length)
{
    memset(aad, 0, AAD);
    memcpy(aad, nonce, NONCE);
    for (unsigned i = 0; i < 4; i++)
        aad[16 + i] = length >> (8 * i);
    aad[22] = 1; /* Encrypted flag, followed by our fixture's session ID. */
    aad[24] = 42;
}

static void oracle(gnutls_aead_cipher_hd_t handle, const unsigned char nonce[NONCE],
                   const unsigned char aad[AAD], size_t length, unsigned char *output)
{
    size_t written = length + BLOCK;
    check(!gnutls_aead_cipher_encrypt(handle, nonce, NONCE, aad, AAD, BLOCK,
                                      plain, length, output, &written) &&
          written == length + BLOCK, "GnuTLS reference encryption");
}

static void reject(const struct cipher_pair *pair, const unsigned char nonce[NONCE],
                   const unsigned char aad[AAD], size_t length, int expected, const char *test)
{
    memset(opened, 0xa5, length);
    check(open_and_verify(pair, nonce, aad, sealed, length, opened) == expected, test);
    for (size_t i = 0; i < length; i++)
        check(opened[i] == 0xa5, "failed verification left caller output unchanged");
    printf("PASS %s\n", test);
}

static double timestamp(clockid_t clock)
{
    struct timespec value;
    check(clock_gettime(clock, &value) == 0, "clock_gettime");
    return value.tv_sec + value.tv_nsec / 1e9;
}

int main(int argc, char **argv)
{
    if (argc != 3 && argc != 4) {
        fprintf(stderr, "usage: %s ECB_DRIVER CBC_DRIVER [benchmark rounds 1-64]\n", argv[0]);
        return EXIT_FAILURE;
    }
    char *end = NULL;
    long rounds = argc == 4 ? strtol(argv[3], &end, 10) : 0;
    check(argc == 3 || (*end == '\0' && rounds >= 1 && rounds <= 64), "rounds out of range");
    alarm(45);
    /* FIPS CAVS vector as carried by Linux crypto/testmgr.h, AES-128 CCM. */
    unsigned char key[BLOCK] = {
        0x1e, 0x2c, 0x7e, 0x01, 0x41, 0x9a, 0xef, 0xc0, 0x0d, 0x58, 0x96, 0x6e, 0x5c, 0xa2, 0x4b, 0xd3,
    };
    unsigned char nonce[NONCE] = {0x4f, 0xa3, 0x19, 0xd3, 0x01, 0x5a, 0xd8, 0x30, 0x60, 0x15, 0x56};
    unsigned char aad[AAD] = {
        0xda, 0xe6, 0x28, 0x9c, 0x45, 0x2d, 0xfd, 0x63, 0x5e, 0xda, 0x4c, 0xb6, 0xe6, 0xfc, 0xf9, 0xb7,
        0x0c, 0x56, 0xcb, 0xe4, 0xe0, 0x05, 0x7a, 0xe1, 0x0a, 0x63, 0x09, 0x78, 0xbc, 0x2c, 0x55, 0xde,
    };
    static const unsigned char kat_input[32] = {
        0x87, 0xa3, 0x36, 0xfd, 0x96, 0xb3, 0x93, 0x78, 0xa9, 0x28, 0x63, 0xba, 0x12, 0xa3, 0x14, 0x85,
        0x57, 0x1e, 0x06, 0xc9, 0x7b, 0x21, 0xef, 0x76, 0x7f, 0x38, 0x7e, 0x8e, 0x29, 0xa4, 0x3e, 0x7e,
    };
    static const unsigned char kat_sealed[48] = {
        0x8a, 0x1e, 0x11, 0xf0, 0x02, 0x6b, 0xe2, 0x19, 0xfc, 0x70, 0xc4, 0x6d, 0x8e, 0xb7, 0x99, 0xab,
        0xc5, 0x4b, 0xa2, 0xac, 0xd3, 0xf3, 0x48, 0xff, 0x3b, 0xb5, 0xce, 0x53, 0xef, 0xde, 0xbb, 0x02,
        0xa9, 0x86, 0x15, 0x6c, 0x13, 0xfe, 0xda, 0x0a, 0x22, 0xb8, 0x29, 0x3d, 0xd8, 0x39, 0x9a, 0x23,
    };
    struct cipher_pair pair = {
        .ecb = open_transform(argv[1], key), .cbc = open_transform(argv[2], key),
    };
    gnutls_aead_cipher_hd_t handle;
    gnutls_datum_t datum = {.data = key, .size = sizeof(key)};
    check(!gnutls_aead_cipher_init(&handle, GNUTLS_CIPHER_AES_128_CCM, &datum), "GnuTLS CCM init");
    printf("GnuTLS %s, AF_ALG drivers %s %s\n", gnutls_check_version(NULL), argv[1], argv[2]);
    check(!seal(&pair, nonce, aad, kat_input, sizeof(kat_input), sealed) &&
          !memcmp(sealed, kat_sealed, sizeof(kat_sealed)), "CAVS AEAD known answer");
    check(!open_and_verify(&pair, nonce, aad, kat_sealed, sizeof(kat_input), opened) &&
          !memcmp(opened, kat_input, sizeof(kat_input)), "CAVS AEAD authenticated open");
    puts("PASS CAVS AEAD known answer and authenticated open");

    for (size_t i = 0; i < MAX_PAYLOAD; i++)
        plain[i] = (unsigned char)(i * 13 + (i >> 8) * 7);
    const size_t lengths[] = {0, 1, 15, 16, 17, 4097, 65537, MAX_PAYLOAD};
    for (size_t i = 0; i < sizeof(lengths) / sizeof(*lengths); i++) {
        size_t length = lengths[i];
        put_u32(nonce + 1, i + 1);
        smb_aad(aad, nonce, length);
        oracle(handle, nonce, aad, length, reference);
        check(!seal(&pair, nonce, aad, plain, length, sealed) &&
              !memcmp(sealed, reference, length + BLOCK), "compare ciphertext and tag");
        check(!open_and_verify(&pair, nonce, aad, reference, length, opened) &&
              !memcmp(opened, plain, length), "compare authenticated plaintext");
        printf("PASS GnuTLS comparison bytes=%zu\n", length);
    }
    sealed[MAX_PAYLOAD] ^= 1;
    reject(&pair, nonce, aad, MAX_PAYLOAD, AUTHENTICATION_FAILURE, "reject bad tag");
    sealed[MAX_PAYLOAD] ^= 1;
    sealed[9] ^= 1;
    reject(&pair, nonce, aad, MAX_PAYLOAD, AUTHENTICATION_FAILURE, "reject changed ciphertext");
    sealed[9] ^= 1;
    aad[21] ^= 1;
    reject(&pair, nonce, aad, MAX_PAYLOAD, AUTHENTICATION_FAILURE, "reject changed AAD");
    aad[21] ^= 1;
    nonce[5] ^= 1;
    reject(&pair, nonce, aad, MAX_PAYLOAD, AUTHENTICATION_FAILURE, "reject changed nonce");
    nonce[5] ^= 1;
    const struct cipher_pair absent_cbc = {.ecb = pair.ecb, .cbc = -1};
    reject(&absent_cbc, nonce, aad, MAX_PAYLOAD, TRANSPORT_FAILURE, "reject transport failure after CTR");
    const struct cipher_pair absent_ecb = {.ecb = -1, .cbc = pair.cbc};
    memset(sealed, 0xa5, sizeof(sealed));
    check(seal(&absent_ecb, nonce, aad, plain, MAX_PAYLOAD, sealed) == TRANSPORT_FAILURE,
          "seal rejects transport failure after CBC-MAC");
    for (size_t i = 0; i < sizeof(sealed); i++)
        check(sealed[i] == 0xa5, "failed seal left caller output unchanged");
    puts("PASS seal rejects transport failure after CBC-MAC without releasing output");

    const size_t batches[] = {4096, 65536, MAX_PAYLOAD};
    for (size_t i = 0; rounds && i < sizeof(batches) / sizeof(*batches); i++) {
        double wall[2] = {0}, cpu[2] = {0};
        size_t length = batches[i];
        for (long round = 0; round < rounds; round++) {
            put_u32(nonce + 1, (uint32_t)(1000 * (i + 1) + round));
            smb_aad(aad, nonce, length);
            for (unsigned order = 0; order < 2; order++) {
                unsigned mode = (order + round) % 2;
                double w = timestamp(CLOCK_MONOTONIC), c = timestamp(CLOCK_PROCESS_CPUTIME_ID);
                if (mode)
                    check(!seal(&pair, nonce, aad, plain, length, sealed), "AF_ALG benchmark");
                else
                    oracle(handle, nonce, aad, length, reference);
                cpu[mode] += timestamp(CLOCK_PROCESS_CPUTIME_ID) - c;
                wall[mode] += timestamp(CLOCK_MONOTONIC) - w;
            }
            check(!memcmp(sealed, reference, length + BLOCK), "benchmark ciphertext and tag");
        }
        for (unsigned mode = 0; mode < 2; mode++)
            printf("bench\t%s\t%zu\t%ld\t%.6f wall s\t%.6f process CPU s\n",
                   mode ? "af_alg_ecb_cbc" : "gnutls_ccm", length, rounds, wall[mode], cpu[mode]);
    }
    gnutls_aead_cipher_deinit(handle);
    close(pair.cbc);
    close(pair.ecb);
    return EXIT_SUCCESS;
}
