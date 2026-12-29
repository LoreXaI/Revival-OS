/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Revival ccm-batch-fixture.c via backend-close/native/extract.py at 138d4fc. */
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

static void prefix(uint8_t *mac_input, const uint8_t *nonce, const uint8_t *aad, size_t length)
{
    size_t aad_blocks = block_round(2 + AAD);
    mac_input[0] = 0x7b; /* Adata=1, (16-2)/2 in bits 5..3, L-1=3. */
    memcpy(mac_input + 1, nonce, NONCE);
    put_u32(mac_input + 1 + NONCE, length);
    mac_input[BLOCK] = 0;
    mac_input[BLOCK + 1] = AAD;
    memcpy(mac_input + BLOCK + 2, aad, AAD);
    memset(mac_input + BLOCK + 2 + AAD, 0, aad_blocks - 2 - AAD);
}

static void counters(uint8_t *stream, const uint8_t *nonce, size_t first, size_t padded)
{
    if (!padded)
        return;
    stream = __builtin_assume_aligned(stream, 4);
    stream[0] = 3;
    memcpy(stream + 1, nonce, NONCE);
    put_u32(stream + 1 + NONCE, first);
    for (size_t offset = BLOCK; offset < padded; offset += BLOCK) {
        memcpy(stream + offset, stream, 1 + NONCE);
        put_u32(stream + offset + 1 + NONCE, first + offset / BLOCK);
    }
}
