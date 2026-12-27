// SPDX-License-Identifier: GPL-3.0-or-later
/* No application, keys or messages outside the original offline fixture. */
#define main original_suite
#include "test.c"
#undef main

static const char *names[] = {"direct", "split144", "iov", "iov_first128"};
static const size_t caps[] = {122880, 130560, 131040, 131072, 131216, 135168};
static const size_t sizes[] = {256, 1024, 2048, 8192};

static size_t positive(enum provider mode, size_t payload, bool publish)
{
    struct fixture f;
    size_t n = payload + 80;
    init(&f, mode, n, 131);
    struct tx *t = &f.tx;
    const struct counters *s = &t->stats;
    CHECK(tx_read(t, f.key) == SEALED);
    CHECK(atomic_load(&t->gate) == PUBLISHED && !tx_cancel(t));
    oracle(&f, payload == 256 * 1024);
    CHECK(s->gathered + s->borrowed == n && s->xored == n && s->wipe == workspace_bytes(t));
    CHECK(s->cbc_bytes == block_round(n) + PREFIX && s->ecb_bytes == block_round(n) + BLOCK);
    size_t ops = mode == NETTLE_FIXTURE ? 0 : s->cbc + s->ecb;
    CHECK(s->setup == (ops ? 6 : 0) && s->accepts == (ops ? 2 : 0));
    CHECK(s->sends == ops && s->receives == ops && s->closes == (ops ? 4 : 0));
    CHECK(s->largest <= batch);
    if (publish) {
        printf("%s,%zu,%zu,%zu,read,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,%zu,"
               "%zu,%zu,%zu,%zu,%zu,%zu,%zu\n",
               names[lab.layout], payload/1024, batch, n, s->cbc, s->ecb, s->cbc_bytes,
               s->ecb_bytes, s->largest, s->gathered, s->xored, s->wipe,
               s->first_cbc, s->first_ecb, s->last_cbc, s->last_ecb, s->setup, s->accepts,
               s->sends, s->receives, s->closes, s->first_iov, s->borrowed);
    }
    drop(&f);
    return s->cbc;
}

static void stop_cbc(struct tx *t, size_t op)
{
    if (op == 1) CHECK(tx_cancel(t));
}

static void stop_stream(struct tx *t, size_t op)
{
    if (op == t->stats.cbc + 2) CHECK(tx_cancel(t));
}

static void negatives(enum provider mode)
{
    rejected(mode);
    struct fixture f;
    init(&f, mode, 131072, 63);
    CHECK(tx_read(&f.tx, f.key) == DECLINE);
    intact(&f);
    CHECK(!f.tx.stats.setup && !f.tx.stats.wipe);
    drop(&f);
    size_t cbc = positive(mode, 262144, false);
    for (unsigned i = 0; i < (mode == NETTLE_FIXTURE ? 7u : 9u); ++i) {
        init(&f, mode, 262224, 55 + i);
        struct tx *t = &f.tx;
        struct faults fault = {0};
        uint8_t tag[BLOCK];
        memset(tag, 0x7d, sizeof(tag));
        t->test = &fault;
        t->tag = tag;
        switch (i) {
        case 0: CHECK(tx_cancel(t)); break;
        case 1: fault.after = stop_cbc; break;
        case 2: fault.after = stop_stream; break;
        case 3: fault.short_send = 1; break;
        case 4: fault.short_receive = 1; break;
        case 5: fault.short_send = cbc + 1; break;
        case 6: fault.short_receive = cbc + 2; break;
        case 7: fault.fail_accept = 1; break;
        case 8: fault.fail_accept = 2; break;
        }
        CHECK(tx_read(t, f.key) == (i == 7 ? DECLINE : DISCARD));
        for (size_t j=0; j<sizeof(tag); ++j) CHECK(tag[j] == 0x7d);
        if (!i || i == 7) {
            intact(&f);
            CHECK(!t->stats.sends && t->stats.closes == (i ? 2u : 0u));
            CHECK(t->stats.wipe == (i ? workspace_bytes(t) : 0));
        } else {
            discarded(t);
            CHECK((t->stats.xored > 0) == (i == 2 || i == 6));
            if (i == 8) CHECK(t->stats.cbc == cbc && !t->stats.ecb);
        }
        drop(&f);
    }
}

int main(int argc, char **argv)
{
    CHECK(argc == 3 && (!strcmp(argv[1], "nettle") || !strcmp(argv[1], "host-aesni")));
    enum provider p = !strcmp(argv[1], "nettle") ? NETTLE_FIXTURE : HOST_AESNI;
    bool matrix = !strcmp(argv[2], "matrix");
    CHECK(matrix || !strcmp(argv[2], "faults"));
    if (matrix)
        puts("mode,read_KiB,batch_B,message_B,entry,cbc,ecb,cbc_B,ecb_B,max_B,gather_B,inplace_B,"
             "workspace_wipe_B,first_cbc_B,first_ecb_B,last_cbc_B,last_ecb_B,setup,accept,send,"
             "recv,close,first_iov,borrowed_B");
    else
        puts("mode,batch_B,known_answers,unaligned,declines,small,aborts,accept_errors,concurrent");
    for (enum layout m=DIRECT; m<=IOV_FIRST128; ++m) {
        for (size_t b=0; b<sizeof(caps)/sizeof(caps[0]); ++b) {
            if (m == IOV_FIRST128 && caps[b] != 131216) continue;
            lab.layout = m;
            lab.batch = batch = caps[b];
            fprintf(stderr, "%s %zu\n", names[m], batch);
            if (matrix) {
                for (size_t k=0; k<sizeof(sizes)/sizeof(sizes[0]); ++k)
                    positive(p, sizes[k]*1024, true);
            } else {
                known_answers(p);
                positive(p, 131073-80, false);
                positive(p, 262144+1, false);
                positive(p, 262144-1, false);
                negatives(p);
                bool threads = batch == BATCH || m == IOV_FIRST128;
                if (threads) CHECK(concurrent(p) > 0);
                printf("%s,%zu,2,3,19,1,7,%u,%u\n", names[m], batch,
                       p == NETTLE_FIXTURE ? 0 : 2, threads);
            }
            fflush(stdout);
        }
    }
    return 0;
}
