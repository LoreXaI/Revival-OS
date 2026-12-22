/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Included only in the standalone MEM-02 setup experiment. One thread, one TX. */
enum slot {
    START, SOCKET_PARENT, BIND_PARENT, SET_KEY, ACCEPT_FIRST, ACCEPT_REPEAT,
    CLOSE_FIRST, CLOSE_REPEAT, FINISH, CLOSE_PARENT, EMPTY, SLOT_COUNT
};
static const char *const labels[SLOT_COUNT] = {
    "start", "socket", "bind", "alg_set_key", "accept4_first", "accept4_repeat",
    "close_child_first", "close_child_repeat", "finish", "close_parent", "empty"
};
struct bucket {
    uint64_t wall, cpu;
    unsigned count;
};
static struct bucket totals[SLOT_COUNT];
static bool accepted[2], timing_error;
static enum slot child_close;

static uint64_t read_ns(clockid_t id);

static enum slot accept_slot(int fd)
{
    /* AF_ALG has one synchronous operation FD in flight. Per parent, the
     * first child stays necessary even if all later children are avoided. */
    int i = fd == drivers[0].fd ? 0 : 1;
    if (fd != drivers[i].fd)
        timing_error = true;
    bool first = !accepted[i];
    accepted[i] = true;
    child_close = first ? CLOSE_FIRST : CLOSE_REPEAT;
    return first ? ACCEPT_FIRST : ACCEPT_REPEAT;
}

static void accumulate(enum slot index, uint64_t w0, uint64_t c0,
                       uint64_t c1, uint64_t w1)
{
    struct bucket *b = totals + index;
    if (!w0 || !c0 || c1 < c0 || w1 < w0 ||
        UINT64_MAX - b->wall < w1 - w0 || UINT64_MAX - b->cpu < c1 - c0) {
        timing_error = true;
        return;
    }
    b->wall += w1 - w0;
    b->cpu += c1 - c0;
    ++b->count;
}

/* GNU C like the parent TU. Preserve errno and evaluate the expression once.
 * Clock acquisition, bookkeeping and nesting contribute to the outer times. */
#define METER(which, expression) ({                                          \
    enum slot index_ = (which);                                             \
    int saved_ = errno;                                                     \
    uint64_t w0_ = read_ns(CLOCK_MONOTONIC);                                \
    uint64_t c0_ = read_ns(CLOCK_THREAD_CPUTIME_ID);                        \
    errno = saved_;                                                         \
    __auto_type result_ = (expression);                                     \
    saved_ = errno;                                                         \
    uint64_t c1_ = read_ns(CLOCK_THREAD_CPUTIME_ID);                        \
    uint64_t w1_ = read_ns(CLOCK_MONOTONIC);                                \
    accumulate(index_, w0_, c0_, c1_, w1_);                                 \
    errno = saved_;                                                         \
    result_;                                                                \
})

static bool report_setup(void)
{
    /* Empty bracket after oracle; measure both full loop and inner spans.
     * Do not subtract these diagnostics from any individual observation. */
    uint64_t w0 = read_ns(CLOCK_MONOTONIC);
    uint64_t c0 = read_ns(CLOCK_THREAD_CPUTIME_ID);
    for (unsigned i = 0; i < 256; ++i)
        (void)METER(EMPTY, 0);
    uint64_t c1 = read_ns(CLOCK_THREAD_CPUTIME_ID);
    uint64_t w1 = read_ns(CLOCK_MONOTONIC);
    if (timing_error || !w0 || !c0 || w1 < w0 || c1 < c0 ||
        !accepted[0] || !accepted[1])
        return false;
    printf("{\"empty_loop_wall_ns\":%" PRIu64 ",\"empty_loop_cpu_ns\":%" PRIu64
           ",\"stages\":{", w1 - w0, c1 - c0);
    for (int i = 0; i < SLOT_COUNT; ++i) {
        const struct bucket *b = totals + i;
        printf("%s\"%s\":{\"n\":%u,\"cpu_ns\":%" PRIu64 ",\"wall_ns\":%" PRIu64 "}",
               i ? "," : "", labels[i], b->count, b->cpu, b->wall);
    }
    printf("},");
    return true;
}
