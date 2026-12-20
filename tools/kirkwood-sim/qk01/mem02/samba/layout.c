/* SPDX-License-Identifier: GPL-3.0-or-later */
/* MEM-02. Synthetic byte movement only. No sockets, keys or cryptography. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { PAGE = 4096, LOT = 120 * 1024, MAX = 8 * 1024 * 1024,
       PREFIX = 64, HEADER = 64, BODY = 16, META = HEADER + BODY };

struct slice { const uint8_t *base; size_t len; };
struct stats { size_t gathered, direct, full, max_slices, lots; };

static void check(int ok)
{
    if (!ok) {
        fputs("MEM-02 layout check failed\n", stderr);
        exit(1);
    }
}

/* The sink stands for the same consumer in each case. Its copy is common
 * and outside the gather counter. No inference about kernel/DMA timing. */
static size_t flatten(uint8_t *out, const struct slice *v, size_t count)
{
    size_t off = 0;
    for (size_t j = 0; j < count; ++j) {
        check(v[j].len > 0 && v[j].len <= LOT - off);
        memcpy(out + off, v[j].base, v[j].len);
        off += v[j].len;
    }
    return off;
}

/* Return the overlapping part of each synthetic vector for one lot. */
static struct stats compare(const struct slice source[5], const uint8_t *expected,
                            size_t total, uint8_t *scratch, uint8_t *sink)
{
    struct stats s = {0};
    for (size_t start = 0; start < total; start += LOT) {
        const size_t n = total - start > LOT ? LOT : total - start;
        struct slice v[5];
        size_t used = 0, pos = 0;
        for (size_t k = 0; k < 5; ++k) {
            size_t lo = start > pos ? start : pos, hi = pos + source[k].len;
            if (hi > start + n) hi = start + n;
            if (lo < hi)
                v[used++] = (struct slice){source[k].base + (lo - pos), hi - lo};
            pos += source[k].len;
        }
        check(pos == total && used > 0 && used <= 4);
        ++s.lots;
        if (s.max_slices < used) s.max_slices = used;

        /* Materialize every lot. The prefix and padding are synthetic. */
        check(flatten(scratch, v, used) == n);
        memcpy(sink, scratch, n);
        check(!memcmp(sink, expected + start, n));

        /* Bypass the temporary for a single contiguous payload range.
         * The first lot and a final lot requiring padding keep the copy. */
        memset(sink, 0x5a, n);
        memset(scratch, 0x33, n);
        if (used == 1) {
            check(start >= PREFIX + META && start + n <= total - source[4].len);
            check(v[0].base == source[3].base + (start - PREFIX - META));
            memcpy(sink, v[0].base, n);
            s.direct += n;
            if (n == LOT) ++s.full;
        } else {
            check(flatten(scratch, v, used) == n);
            memcpy(sink, scratch, n);
            s.gathered += n;
        }
        check(!memcmp(sink, expected + start, n));

        /* Logical scatter. No user gather into scratch for any lot. */
        memset(sink, 0xa5, n);
        check(flatten(sink, v, used) == n && !memcmp(sink, expected + start, n));
    }
    check(s.gathered + s.direct == total);
    s.gathered -= PREFIX + source[4].len; /* count only Samba vectors */
    return s;
}

static void run(size_t data, size_t offset, uint8_t *page, uint8_t *scratch,
                uint8_t *sink, uint8_t *expected)
{
    uint8_t prefix[PREFIX], header[HEADER], body[BODY], zeros[16] = {0};
    uint8_t *payload = page + offset;
    size_t msg = META + data, pad = (16 - msg % 16) % 16;
    size_t total = PREFIX + msg + pad;
    check(data <= MAX && msg > 131072 && offset < PAGE);
    /* Independent contiguous oracle, no actual protocol or secrets. */
    for (size_t i = 0; i < total; ++i)
        expected[i] = (uint8_t)(7 * i + (i >> 7) + (i >> 17));
    memset(expected + PREFIX - 14, 0, 14);
    memset(expected + total - pad, 0, pad);
    memcpy(prefix, expected, PREFIX);
    memcpy(header, expected + PREFIX, HEADER);
    memcpy(body, expected + PREFIX + HEADER, BODY);
    memcpy(payload, expected + PREFIX + META, data);
    struct slice source[] = {{prefix, PREFIX}, {header, HEADER}, {body, BODY},
                             {payload, data}, {zeros, pad}};
    struct stats s = compare(source, expected, total, scratch, sink);
    check(s.direct + s.gathered == msg && !memcmp(payload, expected + PREFIX + META, data));
    printf("%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu\n",
           data, offset, msg, pad, total, s.lots, s.gathered, s.direct, s.full, s.max_slices);
}

int main(void)
{
    static const size_t lengths[] = {
        130993, 131072, 2 * LOT - 145, 2 * LOT - 144, 2 * LOT - 143,
        2 * LOT - 129, 2 * LOT - 128, 1048576, MAX - 1, MAX
    };
    static const size_t offsets[] = {0, 1, 16, PAGE - 1};
    uint8_t *page = aligned_alloc(PAGE, MAX + PAGE);
    uint8_t *scratch = malloc(LOT + 32), *sink = malloc(LOT);
    uint8_t *expected = malloc(MAX + META + PREFIX);
    check(page && scratch && sink && expected);
    puts("data_B,payload_page_offset,message_B,pad_B,sink_B,lots,mono_gather_B,"
         "mono_saved_B,mono_full_saved,max_slices");
    for (size_t i = 0; i < sizeof(lengths) / sizeof(*lengths); ++i)
        for (size_t j = 0; j < sizeof(offsets) / sizeof(*offsets); ++j)
            run(lengths[i], offsets[j], page, scratch + 32, sink, expected);
    free(expected);
    free(sink);
    free(scratch);
    free(page);
    return 0;
}
