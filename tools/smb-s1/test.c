/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Test-only caller. All keys and responses are public fixtures. The linear
 * reference, saved plaintext and comparison buffers are NOT in tx.c. */
#define OFFLINE_CHECKS
#include "tx.c"
#include <nettle/ccm.h>
#include <nettle/version.h>
#include <pthread.h>
#include <stdio.h>
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d\n", __LINE__); exit(1); } } while (0)

/* Set once by this standalone test process, immutable across worker threads. */
static size_t batch;

static void known_answers(enum provider mode)
{
#include "vector.h"
    uint8_t input[32];
    memcpy(input, kat_input, sizeof(input));
    struct tx t = {.batch = batch, .provider = mode, .count = 1, .length = sizeof(input),
                   .v = {{input, sizeof(input)}}};
    CHECK(valid(&t, key));
    CHECK(seal(&t, key, nonce, aad) == SEALED);
    CHECK(!memcmp(input, kat_sealed, sizeof(input)));
    CHECK(!memcmp(t.tf + 4, kat_sealed + sizeof(input), BLOCK));

    /* NIST SP 800-38A F.2.1, first two blocks on separate operations. */
    struct tx c = {.batch = batch, .provider = mode};
    struct workspace *w = calloc(1, workspace_bytes(&c));
    CHECK(w);
    struct cipher_pair pair = {.ecb = -1, .cbc = -1};
    const uint8_t k[] = "\x2b\x7e\x15\x16\x28\xae\xd2\xa6\xab\xf7\x15\x88\x09\xcf\x4f\x3c";
    const uint8_t p[] = "\x6b\xc1\xbe\xe2\x2e\x40\x9f\x96\xe9\x3d\x7e\x11\x73\x93\x17\x2a"
                        "\xae\x2d\x8a\x57\x1e\x03\xac\x9c\x9e\xb7\x6f\xac\x45\xaf\x8e\x51";
    const uint8_t expected[] = "\x76\x49\xab\xac\x81\x19\xb2\x46\xce\xe9\x8e\x9b\x12\xe9\x19\x7d"
                               "\x50\x86\xcb\x9b\x50\x72\x19\xee\x95\xdb\x11\x3a\x91\x76\x78\xb2";
    CHECK(start(&c, &pair, k));
    for (size_t i = 0; i < BLOCK; ++i)
        w->chain[i] = i;
    for (size_t i = 0; i < 2; ++i) {
        memcpy(w->blocks, p + i * BLOCK, BLOCK);
        CHECK(encrypt_blocks(&c, &pair, w, w->blocks, BLOCK, true));
        CHECK(!memcmp(w->blocks, expected + i * BLOCK, BLOCK));
    }
    CHECK(finish(&c, &pair));
    free(w);
}

struct fixture {
    struct tx tx;
    uint8_t key[BLOCK], header[64], body[16];
    uint8_t *plain, *data;
    enum outcome result;
};

static void put_le(uint8_t *p, size_t n)
{
    for (int i = 0; i < 4; ++i)
        p[i] = n >> (i * 8);
}

static void init(struct fixture *f, enum provider mode, size_t length, int id)
{
    CHECK(length > 80 && length <= LIMIT);
    memset(f, 0, sizeof(*f));
    struct tx *t = &f->tx;
    atomic_init(&t->gate, PENDING);
    t->batch = batch;
    t->provider = mode;
    t->length = length;
    t->count = 3;
    f->plain = malloc(length);
    f->data = malloc(length - 80 + 1);
    CHECK(f->plain && f->data);
    f->key[0] = id;
    memcpy(t->tf, "\xfdSMB", 4);
    memset(t->tf + 4, 0xa5, BLOCK);
    put_le(t->tf + 20, id);
    put_le(t->tf + 36, length);
    t->tf[42] = 1;
    t->tf[44] = 42;
    memcpy(f->header, "\xfeSMB", 4);
    f->header[4] = 64;
    f->header[12] = 8;
    f->header[16] = 1;
    f->body[0] = 17;
    f->body[2] = 80;
    put_le(f->body + 4, length - 80);
    memcpy(f->plain, f->header, 64);
    memcpy(f->plain + 64, f->body, 16);
    for (size_t j = 80; j < length; j++)
        f->plain[j] = j ^ (j >> 13) ^ id;
    memcpy(f->data + 1, f->plain + 80, length - 80);
    t->v[0] = (struct iovec){f->header, 64};
    t->v[1] = (struct iovec){f->body, 16};
    t->v[2] = (struct iovec){f->data + 1, length - 80};
}

static void drop(struct fixture *f)
{
    free(f->data);
    free(f->plain);
}

static void intact(const struct fixture *f)
{
    CHECK(!memcmp(f->header, f->plain, 64));
    CHECK(!memcmp(f->body, f->plain + 64, 16));
    CHECK(!memcmp(f->data + 1, f->plain + 80, f->tx.length - 80));
    for (size_t i = 4; i < 20; ++i)
        CHECK(f->tx.tf[i] == 0xa5);
}

static void oracle(struct fixture *f, bool tamper)
{
    struct tx *t = &f->tx;
    size_t n = t->length;
    uint8_t *ref = malloc(n + BLOCK);
    CHECK(ref);
    const uint8_t *a = t->tf + 20;
    struct ccm_aes128_ctx ctx;
    ccm_aes128_set_key(&ctx, f->key);
    ccm_aes128_encrypt_message(&ctx, NONCE, a, AAD, a, BLOCK, n + BLOCK, ref, f->plain);
    CHECK(!memcmp(f->header, ref, 64) && !memcmp(f->body, ref + 64, 16));
    CHECK(!memcmp(f->data + 1, ref + 80, n - 80));
    CHECK(!memcmp(t->tf + 4, ref + n, BLOCK));
    if (tamper) {
        uint8_t *out = malloc(n), aad[AAD], nonce[NONCE];
        CHECK(out);
        memcpy(aad, a, AAD);
        memcpy(nonce, a, NONCE);
        CHECK(ccm_aes128_decrypt_message(&ctx, NONCE, nonce, AAD, aad, BLOCK, n, out, ref));
        CHECK(!memcmp(out, f->plain, n));
        uint8_t *cases[] = {nonce, aad + 31, ref + batch, ref + n};
        for (size_t i = 0; i < 4; ++i) {
            *cases[i] ^= 1;
            CHECK(!ccm_aes128_decrypt_message(&ctx, NONCE, nonce, AAD, aad, BLOCK, n, out, ref));
            *cases[i] ^= 1;
        }
        free(out);
    }
    explicit_bzero(&ctx, sizeof(ctx));
    free(ref);
}

static void test_length(enum provider mode, size_t n)
{
    static int id;
    struct fixture f;
    init(&f, mode, n, ++id);
    struct tx *t = &f.tx;
    CHECK(valid(t, f.key));
    if (n <= 131072) {
        CHECK(tx_read(t, f.key) == DECLINE);
        intact(&f);
        CHECK(!t->stats.wipe);
        drop(&f);
        init(&f, mode, n, id);
        CHECK(seal(t, f.key, t->tf + 20, t->tf + 20) == SEALED);
    } else {
        CHECK(tx_read(t, f.key) == SEALED);
    }
    CHECK(!tx_cancel(t));
    CHECK(atomic_load(&t->gate) == PUBLISHED);
    oracle(&f, n == 131073);
    const struct counters *s = &t->stats;
    size_t padded = (n + 15) / 16 * 16;
    size_t gathered = n <= 131072 ? n : batch - PREFIX;
    if (n > 131072 && n % BLOCK)
        gathered += (n + PREFIX) % batch;
    CHECK(s->gathered == gathered && s->xored == n && s->wipe == (batch + 2 * BLOCK));
    CHECK(s->cbc_bytes == padded + 64 && s->ecb_bytes == padded + 16);
    CHECK(s->cbc == (padded + 64 + batch - 1) / batch);
    CHECK(s->ecb == (padded + 16 + batch - 1) / batch);
    size_t ops = mode == NETTLE_FIXTURE ? 0 : s->cbc + s->ecb;
    CHECK(s->accepts == (ops ? 2 : 0) && s->sends == ops && s->receives == ops);
    CHECK(s->closes == (ops ? 4 : 0) && s->setup == (ops ? 6 : 0));
    CHECK(s->largest <= batch);
    CHECK((s->cbc - 1) * batch + s->last_cbc == s->cbc_bytes);
    CHECK((s->ecb - 1) * batch + s->last_ecb == s->ecb_bytes);
    printf("%zu,%zu,%s,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu\n",
           batch, n, n > 131072 ? "read" : "core", s->cbc, s->ecb, s->cbc_bytes, s->ecb_bytes,
           s->largest, s->gathered, s->xored, s->wipe,
           s->first_cbc, s->first_ecb, s->last_cbc, s->last_ecb, s->setup, s->accepts,
           s->sends, s->receives, s->closes);
    drop(&f);
}

static void rejected(enum provider mode)
{
    for (int i = 0; i < 19; ++i) {
        struct fixture f;
        init(&f, mode, 131073, 70 + i);
        struct tx *t = &f.tx;
        struct faults fault = {0};
        t->test = &fault;
        switch (i) {
        case 0: t->v[2].iov_base = t->v[1].iov_base; break;
        case 1: t->v[1].iov_base = t->tf; break;
        case 2: t->v[0].iov_len = SIZE_MAX; break;
        case 3: t->v[2].iov_len--; break;
        case 4: t->count = 4; break;
        case 5: t->v[2].iov_base = NULL; break;
        case 6: t->tf[36] ^= 1; break;
        case 7: t->v[2].iov_len = LIMIT + 1; break;
        case 8: t->v[0].iov_base = f.key; break;
        case 9: f.header[20] = f.plain[20] = 1; break;
        case 10: f.body[2] = f.plain[66] = 81; break;
        case 11: fault.no_memory = true; break;
        case 12: t->provider = NO_PROVIDER; break;
        case 13: t->batch = 0; break;
        case 14: t->batch = 131088; break;
        case 15: t->batch = SIZE_MAX; break;
        case 16: t->tag = t->v[1].iov_base; break;
        case 17: t->tag = f.key; break;
        case 18: t->tag = t->tf + 4; break;
        }
        CHECK(tx_read(t, f.key) == DECLINE);
        CHECK(atomic_load(&t->gate) == DECIDED);
        intact(&f);
        CHECK(!t->stats.cbc && !t->stats.ecb && !t->stats.xored);
        drop(&f);
    }
}

static void discarded(struct tx *t)
{
    CHECK(atomic_load(&t->gate) != PUBLISHED);
    CHECK(t->stats.wipe == (batch + 2 * BLOCK));
    for (size_t i = 4; i < 20; ++i)
        CHECK(t->tf[i] == 0xa5);
    for (size_t i = 0; i < 3; ++i) {
        const uint8_t *p = t->v[i].iov_base;
        for (size_t j = 0; j < t->v[i].iov_len; ++j)
            CHECK(!p[j]);
    }
    if (t->provider != NETTLE_FIXTURE)
        CHECK(t->stats.accepts + 2 - (t->test && t->test->fail_accept != 0)
              == t->stats.closes);
}

static void accept_errors(void)
{
    puts("accept,send,recv,close,cbc,ecb,workspace_wipe_B,result");
    for (size_t op = 1; op <= 2; ++op) {
        struct fixture f;
        init(&f, HOST_AESNI, LIMIT, 100 + op);
        struct tx *t = &f.tx;
        struct faults fault = {.fail_accept = op};
        t->test = &fault;
        uint8_t tag[BLOCK];
        memset(tag, 0x7d, sizeof(tag));
        t->tag = tag;
        enum outcome answer = tx_read(t, f.key);
        const struct counters *s = &t->stats;
        CHECK(atomic_load(&t->gate) == DECIDED);
        size_t done = op == 1 ? 0 : (LIMIT + PREFIX + BATCH - 1) / BATCH;
        CHECK(s->accepts == op && s->sends == done && s->receives == done);
        CHECK(s->closes == op + 1 && s->wipe == workspace_bytes(t));
        CHECK(s->cbc == done && !s->ecb && !s->xored);
        for (size_t i = 0; i < sizeof(tag); ++i)
            CHECK(tag[i] == 0x7d);
        if (op == 1) {
            CHECK(answer == DECLINE);
            intact(&f);
        } else {
            CHECK(answer == DISCARD);
            discarded(t);
        }
        printf("%zu,%zu,%zu,%zu,%zu,%zu,%zu,%s\n", s->accepts, s->sends,
               s->receives, s->closes, s->cbc, s->ecb, s->wipe,
               answer == DECLINE ? "decline" : "discard");
        drop(&f);
    }
}

static void stop_late(struct tx *t, size_t op)
{
    size_t n = block_round(t->length);
    if (op == (n + 64 + batch - 1) / batch + (n + 16 + batch - 1) / batch)
        CHECK(tx_cancel(t));
}

static void aborts(enum provider mode)
{
    size_t cbc = (131088 + 64 + batch - 1) / batch;
    size_t ecb = (131088 + 16 + batch - 1) / batch;
    for (int i = 0; i < 6; ++i) {
        struct fixture f;
        init(&f, mode, 131073, 90 + i);
        struct tx *t = &f.tx;
        struct faults fault = {0};
        t->test = &fault;
        switch (i) {
        case 0: fault.short_send = 1; break;
        case 1: fault.short_receive = 2; break;
        case 2: fault.short_send = cbc + 2; break;
        case 3: fault.short_receive = cbc + ecb; break;
        case 4: fault.after = stop_late; break;
        case 5: CHECK(tx_cancel(t)); break;
        }
        CHECK(tx_read(t, f.key) == DISCARD);
        if (i == 5) {
            intact(&f);
            CHECK(!t->stats.wipe);
        } else {
            discarded(t);
            CHECK((t->stats.xored > 0) == (i >= 2));
        }
        drop(&f);
    }
}

static void rendezvous(pthread_barrier_t *b)
{
    int status = pthread_barrier_wait(b);
    CHECK(!status || status == PTHREAD_BARRIER_SERIAL_THREAD);
}

static void hold(struct tx *t, size_t op)
{
    if (op == t->stats.cbc + 2) {
        rendezvous(t->test->arg);
        rendezvous(t->test->arg);
    }
}

static void *run(void *arg)
{
    struct fixture *f = arg;
    f->result = tx_read(&f->tx, f->key);
    return NULL;
}

static void before_tag(struct tx *t)
{
    CHECK(atomic_load(&t->gate) == DECIDED);
    ++*(unsigned *)t->test->arg;
    for (size_t i = 0; i < BLOCK; ++i)
        CHECK(t->tag[i] == 0x7d);
    CHECK(!tx_cancel(t));
    for (size_t i = 4; i < 20; ++i)
        CHECK(t->tf[i] == 0xa5);
}

static size_t concurrent(enum provider mode)
{
    struct fixture f[2];
    pthread_t threads[2];
    pthread_barrier_t gate;
    CHECK(!pthread_barrier_init(&gate, NULL, 2));
    unsigned called = 0;
    uint8_t tags[2][BLOCK];
    memset(tags, 0x7d, sizeof(tags));
    struct faults fault = {.after = hold, .arg = &gate};
    struct faults success = {.before_tag = before_tag, .arg = &called};
    for (int i = 0; i < 2; ++i) {
        init(&f[i], mode, LIMIT - 1 + i, 120 + i);
        f[i].tx.test = i ? &success : &fault;
        f[i].tx.tag = tags[i];
        CHECK(!pthread_create(&threads[i], NULL, run, &f[i]));
        if (!i)
            rendezvous(&gate);
    }
    CHECK(atomic_load(&f[0].tx.gate) == PENDING && atomic_load(&f[1].tx.gate) == PENDING);
    CHECK(tx_cancel(&f[0].tx));
    rendezvous(&gate);
    for (int i = 0; i < 2; ++i)
        CHECK(!pthread_join(threads[i], NULL));
    CHECK(f[0].result == DISCARD && f[0].tx.stats.xored == batch - BLOCK);
    discarded(&f[0].tx);
    CHECK(f[1].result == SEALED);
    CHECK(atomic_load(&f[1].tx.gate) == PUBLISHED);
    CHECK(called == 1 && !memcmp(tags[1], f[1].tx.tf + 4, BLOCK));
    for (size_t i = 0; i < BLOCK; ++i)
        CHECK(tags[0][i] == 0x7d);
    oracle(&f[1], false);
    size_t revoked = f[0].tx.stats.xored;
    CHECK(!pthread_barrier_destroy(&gate));
    drop(f);
    drop(f + 1);
    return revoked;
}

int main(int argc, char **argv)
{
    CHECK(argc == 2);
    batch = BATCH;
    if (!strcmp(argv[1], "accept-errors")) {
        accept_errors();
        return 0;
    }
    enum provider mode = NETTLE_FIXTURE;
    if (!strcmp(argv[1], "host-aesni"))
        mode = HOST_AESNI;
    else
        CHECK(!strcmp(argv[1], "nettle"));
    CHECK(nettle_version_major() == 3 && nettle_version_minor() == 10);
    known_answers(mode);
    printf("batch_B,message_B,entry,cbc,ecb,cbc_B,ecb_B,max_B,gather_B,inplace_B,workspace_wipe_B,"
           "first_cbc_B,first_ecb_B,last_cbc_B,last_ecb_B,setup,accept,send,recv,close\n");
    const size_t cases[] = {81, 95, 96, 97, batch-65, batch-64, batch-63,
                            batch-17, batch-16, batch-15, batch-1, batch, batch+1, 122960, 131071, 131072, 131073, 131152,
                            262224, 2*batch-65, 2*batch-64, 2*batch-63, 2*batch-17, 2*batch-16, 2*batch-15, 2*batch-1, 2*batch, 2*batch+1, LIMIT - 1, LIMIT};
    for (size_t i = 0; i < sizeof(cases) / sizeof(*cases); ++i)
        test_length(mode, cases[i]);
    rejected(mode);
    aborts(mode);
    size_t revoked = concurrent(mode);
#ifdef __arm__
    const char *target = "arm926";
#else
    const char *target = "host";
#endif
    fprintf(stderr, "%s,%s,%zu,2,30,19,6,%zu,%u,%u,%zu,%zu\n",
            target, argv[1], batch, revoked, LIMIT - 1, LIMIT,
            batch + 2 * BLOCK, sizeof(struct cipher_pair));
    return 0;
}
