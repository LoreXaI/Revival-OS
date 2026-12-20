/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Offline TX experiment. No Samba hooks, negotiation, key or nonce generation.
 * Caller owns one fresh zeroed transaction and the entire writable reply
 * exclusively until return. No concurrent access except tx_cancel(). */
#ifndef REVIVAL_NATIVE_TX_H
#define REVIVAL_NATIVE_TX_H
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/uio.h>

enum { BLOCK = 16, NONCE = 11, AAD = 32, PREFIX = 64, LIMIT = 8388608 + 80 };
enum provider { NO_PROVIDER, NETTLE_FIXTURE, HOST_AESNI, MARVELL_CESA };
enum outcome { DISCARD, DECLINE, SEALED };
enum gate { PENDING, CANCELLED, DECIDED, PUBLISHED };

struct counters {
    size_t cbc, ecb, cbc_bytes, ecb_bytes, largest, gathered, xored;
    size_t first_cbc, first_ecb, last_cbc, last_ecb;
    size_t setup, accepts, sends, receives, closes, wipe;
};

struct tx {
    struct iovec v[3];
    size_t count, length, batch;     /* bytes, fixed per request before start */
    uint8_t tf[52];                 /* transform, tag [4,20), AAD [20,52) */
    enum provider provider;
    atomic_int gate;                /* DECIDED closes cancellation, not readiness */
    struct counters stats;
#ifdef OFFLINE_CHECKS
    struct faults *test;
#endif
};

bool tx_cancel(struct tx *t);
enum outcome tx_read(struct tx *t, const uint8_t key[BLOCK]);
#endif
