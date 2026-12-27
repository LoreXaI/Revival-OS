/* SPDX-License-Identifier: GPL-2.0-only */
#include "f6.inc"
#include "f6_counts.inc"

static struct device ge[2];
static struct net_device net[2];
static struct mv643xx_eth_private priv[2];
static const char *bits[] = { "000\n", "001\n", "010\n", "011\n",
                              "100\n", "101\n", "110\n", "111\n" };
static int edges, blocked, malformed, rollbacks;

static void balanced(void)
{
    assert(!masked && !has_rtnl && !bh && !f25_lock);
}

static void witness(int p, int want)
{
    char buf[PAGE_SIZE];
    struct device_attribute *a = &dev_attr_f6_mode;
    assert(a->show(&ge[p], a, buf) == 4 && !strcmp(buf, bits[want]));
    assert(priv[p].f6_mode == want);
    balanced();
}

static void change(int p, const char *s, size_t n, int want, int rc)
{
    struct device_attribute *a = &dev_attr_f6_mode;
    unsigned int from = priv[p].f6_mode, other = priv[1-p].f6_mode;
    int nw = writes, nl = locks;
    assert(a->store(&ge[p], a, s, n) == (rc ? rc : (ssize_t)n));
    balanced();
    assert(writes == nw + (!rc && want != from));
    if (!rc && want == from)
        assert(nl == locks);
    witness(p, rc ? from : want);
    witness(1-p, other);
}

static void set(int p, int dest)
{
    change(p, bits[dest], 4, dest, 0);
}

static void veto_both(void)
{
    for (int p = 0; p < 2; ++p) {
        int now = priv[p].f6_mode;
        change(p, bits[now ^ 7], 3, 0, -EBUSY);
        set(p, now);
        blocked++;
    }
}

static void transitions(void)
{
    for (int p = 0; p < 2; ++p) {
        for (int other = 0; other < 8; ++other) {
            set(1-p, other);
            for (int from = 0; from < 8; ++from)
                for (int to = 0; to < 8; ++to)
                    for (int len = 3; len <= 4; ++len) {
                        set(p, from);
                        change(p, bits[to], len, to, 0);
                        edges++;
                    }
        }
        set(p, 0);
        set(1-p, 0);
    }
    assert(edges == 2048);
}

static void invalid_inputs(void)
{
    set(0, 3);
    set(1, 5);
    for (int p = 0; p < 2; ++p) {
        for (int i = 0; i < 4; ++i)
            for (int v = 0; v <= 255; ++v) {
                char s[] = "111\n";
                if (i < 3 ? (v == '0' || v == '1') : v == '\n')
                    continue;
                s[i] = v;
                change(p, s, 4, 0, -EINVAL);
                malformed++;
            }
        for (int len = 0; len < 6; ++len)
            if (len != 3 && len != 4) {
                change(p, "111\n\n", len, 0, -EINVAL);
                malformed++;
            }
    }
}

static void faults(void)
{
    for (int p = 0; p < 2; ++p) {
        boot_phase = 1;
        change(p, bits[7], 4, 0, -EBUSY);
        boot_phase = SYSTEM_RUNNING;
        net[p].reg_state = 0;
        change(p, bits[7], 4, 0, -EBUSY);
        net[p].reg_state = NETREG_REGISTERED;
        admin = 0;
        change(p, bits[7], 4, 0, -EPERM);
        admin = 1;
        external_rtnl = 1;
        change(p, bits[7], 4, 0, -EBUSY);
        external_rtnl = 0;
    }
    /* Inject blockers separately and in combination. Some states are
     * impossible during normal operation. Real sequences follow below. */
    for (int mask = 1; mask < 64; ++mask) {
        t0_stride = mask & 1;
        t0_period = mask & 2;
        t0_pending = mask & 4;
        f25_readers = mask & 8;
        mv_f25_active = mask & 16;
        f25_prepared = mask & 32;
        veto_both();
    }
    t0_stride = t0_period = t0_pending = f25_readers = 0;
    mv_f25_active = f25_prepared = false;
}

static void stats(int p, int err, const char *expected)
{
    struct device_attribute *a = &dev_attr_f6_stats;
    char line[PAGE_SIZE];
    int rc = a->show(&ge[p], a, line);
    if (err)
        assert(rc == err);
    else
        assert(rc == (int)strlen(expected) && !strcmp(line, expected));
    balanced();
}

static void capture(void)
{
    const char *sizes = "4096,4096,4096,4096,0";
    struct inode ino[4] = {0};
    struct file file[4] = {0};
    set(0, 3);
    set(1, 5);
    t0_ifindex = net[1].ifindex;
    t0_peer = net[0].ifindex;
    for (int fault = 0; fault < 4; ++fault) {
        fail_at = calls + fault;
        assert(f25_sizes_set(sizes, NULL) == -ENOMEM);
        assert(!f25_prepared && !live);
        witness(0, 3);
        witness(1, 5);
    }
    fail_at = -1;
    assert(f25_sizes_set("0,0,0,0,0", NULL) == -EINVAL);
    assert(!f25_sizes_set(sizes, NULL) && live);
    veto_both();
    assert(!t0_set("97", NULL));
    assert(!f25_set("2,3,1,2,1445,10000,7,1,3,1445,10001", NULL));
    veto_both();
    stats(0, -EBUSY, NULL);
    assert(!t0_set("0", NULL));
    stats(1, -EBUSY, NULL);
    veto_both();
    assert(!f25_set("0", NULL));
    veto_both();
    /* Counter injection only, intentionally reverse bank order. */
    t0_banks[0].f6.tx_calls = 71;
    t0_banks[0].f6.suppressed = 6;
    t0_banks[1].f6.r1_calls = 32;
    t0_banks[1].f6.r1_ok = 31;
    t0_banks[1].f6.tx_calls = 42;
    stats(0, 0, "f6-v1 3 3 32 31 42 0\n");
    stats(1, 0, "f6-v1 7 5 0 0 71 6\n");
    for (unsigned long id = 0; id < 4; ++id) {
        ino[id].data = (void *)id;
        assert(!f25_open(&ino[id], &file[id]));
    }
    for (int id = 0; id < 4; ++id) {
        assert(f25_sizes_set("0", NULL) == -EBUSY);
        veto_both();
        assert(!f25_release(&ino[id], &file[id]));
    }
    assert(!f25_sizes_set("0", NULL) && !live);
    stats(0, -EBUSY, NULL);
    t0_peer = 0;
    assert(!t0_set("1", NULL) && !t0_set("0", NULL));
    veto_both(); /* Frozen T0 even without dynamic banks. */
    stats(0, -ENODATA, NULL);
    stats(1, 0, "f6-v1 7 5 0 0 0 0\n");
    assert(!f25_sizes_set("0", NULL) && !live);
    set(0, 0);
    set(1, 0);
}

static void rollback(void)
{
    /* Example caller recovery, not an atomic two-device operation. */
    for (int p = 0; p < 2; ++p)
        for (int from = 0; from < 8; ++from)
            for (int to = 0; to < 8; ++to) {
                set(p, from);
                set(1-p, 7-from);
                set(p, to);
                external_rtnl = 1;
                change(1-p, bits[7-to], 4, 0, -EBUSY);
                external_rtnl = 0;
                if (from != to)
                    set(p, from);
                witness(p, from);
                witness(1-p, 7-from);
                rollbacks++;
            }
    set(0, 0);
    set(1, 0);
}

#include "exports.h"

int main(void)
{
    assert(f6_group.attrs[0] == &dev_attr_f6_mode.attr);
    assert(f6_group.attrs[1] == &dev_attr_f6_stats.attr);
    assert(!f6_group.attrs[2] && !dev_attr_f6_stats.store);
    assert(dev_attr_f6_mode.attr.mode == 0600 && dev_attr_f6_stats.attr.mode == 0400);
    for (int p = 0; p < 2; ++p) {
        net[p] = (struct net_device){3 + p*4, NETREG_REGISTERED, &priv[p]};
        priv[p].dev = &net[p];
        ge[p].dev = &net[p];
        witness(p, 0);
    }
    transitions();
    invalid_inputs();
    faults();
    capture();
    rollback();
    exports();
    assert(!f25_readers && !t0_period && !f25_prepared && !live);
    printf("{\"transitions\":%d,\"invalid\":%d,\"busy\":%d,"
           "\"partial_rollback\":%d,\"allocation_faults\":4,\"ports\":2}\n",
           edges, malformed, blocked, rollbacks);
}
