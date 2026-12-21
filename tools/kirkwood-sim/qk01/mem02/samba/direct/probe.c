/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Linux host only. Reuse r5's public fixtures, oracle and error injection. */
#define main original_suite
#include "test.c"
#undef main

static struct fixture *active;
static uint8_t *scratch;
static size_t borrowed, whole;

ssize_t __real_sendmsg(int, const struct msghdr *, int);
ssize_t __real_recv(int, void *, size_t, int);

ssize_t __wrap_sendmsg(int fd, const struct msghdr *m, int flags)
{
    struct tx *t = &active->tx;
    size_t i = t->stats.sends - 1;
    CHECK(m->msg_iovlen == 1 && flags == (MSG_DONTWAIT | MSG_NOSIGNAL));
    struct iovec v = m->msg_iov[0];
    if (!i) {
        scratch = v.iov_base;
        for (size_t j = 0; j < t->count; ++j)
            CHECK(disjoint(scratch, BATCH, t->v[j].iov_base, t->v[j].iov_len));
    }
    const size_t end = PREFIX + t->length;
    if (i * BATCH < end)
        intact(active);  /* before each CBC submission */
    if (TRIAL && i && i * BATCH < end &&
        ((i + 1) * BATCH <= end || !(end % BLOCK))) {
        const size_t offset = i * BATCH - PREFIX - 80;
        size_t span = end - i * BATCH;
        if (span > BATCH)
            span = BATCH;
        CHECK(v.iov_base == active->data + 1 + offset);
        size_t cut = t->test->short_send == i + 1 ? BLOCK : 0;
        CHECK(v.iov_len == span - cut && v.iov_len % BLOCK == 0);
        borrowed += span;
        whole += span == BATCH;
    } else {
        CHECK(v.iov_base == scratch);
    }
    return __real_sendmsg(fd, m, flags);
}

ssize_t __wrap_recv(int fd, void *b, size_t n, int flags)
{
    CHECK(b == scratch && n <= BATCH && flags == MSG_WAITALL);
    return __real_recv(fd, b, n, flags);
}

static void cancel_second(struct tx *t, size_t op)
{
    if (op == 2) {
        intact(active);
        CHECK(!t->stats.ecb && tx_cancel(t));
    }
}

static void run_one(size_t n, size_t phase, int fault)
{
    struct fixture f;
    init(&f, HOST_AESNI, n, 202);
    struct tx *t = &f.tx;
    void *base = NULL;
    CHECK(!posix_memalign(&base, 64, n + 64));
    uint8_t *saved = f.data;
    f.data = (uint8_t *)base + phase - 1;
    memcpy(f.data + 1, saved + 1, n - 80);
    t->v[2].iov_base = f.data + 1;
    struct faults faults = {0};
    switch (fault) {
    case 1: faults.short_send = 2; break;
    case 2: faults.short_receive = 2; break;
    case 3: faults.after = cancel_second; break;
    }
    t->test = &faults;
    active = &f;
    scratch = NULL;
    borrowed = whole = 0;
    enum outcome answer = tx_read(t, f.key);
    if (fault) {
        CHECK(answer == DISCARD && !t->stats.xored);
        discarded(t);
    } else {
        CHECK(answer == SEALED && atomic_load(&t->gate) == PUBLISHED);
        oracle(&f, false);
        CHECK(t->stats.gathered + borrowed == n);
        printf("%zu,%zu,%zu,%zu,%zu,%zu,%zu\n",
               n, phase, t->stats.gathered, borrowed, whole, t->stats.cbc, t->stats.ecb);
    }
    active = NULL;
    f.data = saved;
    free(base);
    drop(&f);
}

int main(void)
{
    batch = BATCH;
    puts("message_B,payload_mod64,gather_B,direct_B,full_direct,cbc,ecb");
    const size_t lengths[] = {131073, 131088, 245696, 245697, 245712, 1048656, LIMIT};
    const size_t phases[] = {1, 56};
    for (size_t i = 0; i < sizeof(phases) / sizeof(*phases); ++i) {
        for (size_t j = 0; j < sizeof(lengths) / sizeof(*lengths); ++j)
            run_one(lengths[j], phases[i], 0);
        for (int k = 1; k <= 3; ++k)
            run_one(245697, phases[i], k);
    }
    return 0;
}
