/* SPDX-License-Identifier: GPL-2.0-only */
/* Inject denied, accepted, denied, including a denial beyond page zero.
 * Keep the original write decision, clocks, encoding and proc read. */
static bool completed;
static unsigned int rearms;
#define INT_MASK 0x10
#define writel(value, address) do { \
    assert((address) == INT_MASK && (value) == 0x1234); ++rearms; \
} while (0)
#define napi_complete_done(n, work) (completed)

static void complete(struct mv643xx_eth_private *mp, struct t0_bank *b,
                     struct t0_sample *s)
{
    unsigned base = 0, mask = 0x1234;
#include "complete.inc"
}

static void emit_file(const char *suffix, int port, const void *buf, int n)
{
    char name[32];
    assert(n > 0 && n < PAGE_SIZE);
    snprintf(name, sizeof(name), "ge%d.%s", port, suffix);
    FILE *f = fopen(name, "wx");
    assert(f && fwrite(buf, 1, n, f) == (size_t)n && !fclose(f));
}

static void exports(void)
{
    char buf[PAGE_SIZE];
    set(0, 0);
    set(1, 4);
    t0_ifindex = net[1].ifindex;
    t0_peer = net[0].ifindex;
    assert(!t0_set("1", NULL));
    for (int p = 0; p < 2; ++p) {
        struct t0_bank *b = &t0_banks[1-p];
        rearms = 0;
        for (int i = 0; i < 3; ++i) {
            struct t0_sample *s = t0_begin(b, 64);
            s->reads = 1;
            s->cause[0].main_ns = ktime_get_ns();
            s->reason = "write";
            completed = (i == 1);
            complete(&priv[p], b, s);
            assert(s->accepted == completed && !!s->write == (!p || completed));
            s->tail = ktime_get_ns();
            t0_finish(s);
            b->total.polls++;
            b->total.complete++;
            b->total.poll_cause[0]++;
        }
        assert(rearms == (p ? 1 : 3) && b->total.denied == 2);
    }
    assert(!t0_set("0", NULL));
    for (int p = 0; p < 2; ++p) {
        t0_port = 1-p;
        struct inode ino = {.data = (void *)(unsigned long)t0_port};
        struct file file = {0};
        loff_t off = 0;
        assert(!f25_open(&ino, &file));
        emit_file("page", p, buf, t0_get(buf, NULL));
        emit_file("stats", p, buf, f6_stats_show(&ge[p], &dev_attr_f6_stats, buf));
        int n = f25_read(&file, buf, sizeof(buf), &off);
        assert(n == 3*184 && !f25_read(&file, buf, sizeof(buf), &off));
        emit_file("poll", p, buf, n);
        assert(!f25_release(&ino, &file));
    }
    assert(!f25_sizes_set("0", NULL));
    set(1, 0);
}
