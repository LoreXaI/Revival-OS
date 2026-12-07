#ifndef REVIVAL_CESA_SHA1_STREAM_H
#define REVIVAL_CESA_SHA1_STREAM_H

#include <stdint.h>

enum { REVIVAL_SHA1_BLOCK_BYTES = 64, REVIVAL_AF_ALG_MAX_PAGES = 16 };

struct revival_cesa_sha1_stream {
    size_t remaining;
    size_t buffered;
    size_t page_bytes;
    size_t window_bytes;
    unsigned char tail[REVIVAL_SHA1_BLOCK_BYTES];
};

static inline int revival_cesa_sha1_start(int operation, struct revival_cesa_sha1_stream *stream,
                                          size_t bytes)
{
    long page_bytes = sysconf(_SC_PAGESIZE);
    int send_bytes;
    socklen_t option_bytes = sizeof(send_bytes);
    if (getsockopt(operation, SOL_SOCKET, SO_SNDBUF, &send_bytes, &option_bytes) != 0)
        return -1;
    if (page_bytes < REVIVAL_SHA1_BLOCK_BYTES || page_bytes % REVIVAL_SHA1_BLOCK_BYTES ||
        option_bytes != sizeof(send_bytes) || send_bytes <= page_bytes) {
        errno = EOPNOTSUPP;
        return -1;
    }
    /* Match hash_sendmsg() in Linux 6.12. AF_ALG limits an internal
     * request by both ALG_MAX_PAGES and the socket send buffer. */
    size_t pages = 1 + ((size_t)send_bytes - 1) / (size_t)page_bytes;
    if (pages > REVIVAL_AF_ALG_MAX_PAGES)
        pages = REVIVAL_AF_ALG_MAX_PAGES;
    stream->remaining = bytes;
    stream->buffered = 0;
    stream->page_bytes = page_bytes;
    stream->window_bytes = pages * stream->page_bytes;
    return 0;
}

static inline int revival_cesa_sha1_send(int operation, struct revival_cesa_sha1_stream *stream,
                                         const unsigned char *data, size_t length)
{
    while (length) {
        size_t count = length;
        if ((uintptr_t)data % REVIVAL_SHA1_BLOCK_BYTES) {
            /* A page break in an unaligned buffer can leave a partial SHA
             * block inside AF_ALG. Keep this send within one SG window. */
            size_t limit = stream->window_bytes - (uintptr_t)data % stream->page_bytes;
            if (count > limit)
                count = limit - limit % REVIVAL_SHA1_BLOCK_BYTES;
        }
        if (af_alg_sha1_send(operation, data, count, count < stream->remaining) != 0)
            return -1;
        stream->remaining -= count;
        data += count;
        length -= count;
    }
    return 0;
}

/* AF_ALG may finalize only on the last send. Coalesce blocks split by
 * application segment boundaries while passing the bulk directly to send. */
static inline int revival_cesa_sha1_push(int operation, struct revival_cesa_sha1_stream *stream,
                                         const void *input, size_t length)
{
    const unsigned char *data = (const unsigned char *)input;
    if (length > stream->remaining - stream->buffered) {
        errno = EINVAL;
        return -1;
    }
    if (length == 0)
        return 0;

    if (stream->buffered) {
        size_t fill = REVIVAL_SHA1_BLOCK_BYTES - stream->buffered;
        size_t take = length < fill ? length : fill;
        memcpy(stream->tail + stream->buffered, data, take);
        stream->buffered += take;
        data += take;
        length -= take;

        if (stream->buffered < REVIVAL_SHA1_BLOCK_BYTES && stream->buffered < stream->remaining)
            return 0;
        if (revival_cesa_sha1_send(operation, stream, stream->tail, stream->buffered) != 0)
            return -1;
        stream->buffered = 0;
    }

    size_t bulk = length;
    if (length < stream->remaining)
        bulk -= length % REVIVAL_SHA1_BLOCK_BYTES;
    if (revival_cesa_sha1_send(operation, stream, data, bulk) != 0)
        return -1;

    if (length != bulk) {
        stream->buffered = length - bulk;
        memcpy(stream->tail, data + bulk, stream->buffered);
    }
    return 0;
}

#endif
