#!/usr/bin/env python3
"""Exercise the ETH-00 poll and accounting code with mocked rings on the host.

Usage: python3 test-eth00.py PATH_TO_PATCHED_mv643xx_eth.c
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]).read_text()
fields = re.findall(r"^\s*POLLSTAT\((\w+)\),$", src, re.M)
assert len(set(fields)) == len(fields) == 29
assert all(len("poll_" + f) < 32 for f in fields)
stats = src.split("struct mv643xx_poll_stats {", 1)[1].split("};", 1)[0]
assert re.findall(r"u64 (\w+);", stats) == fields
poll = src[src.index("struct mv643xx_poll_sample {"):src.index("static inline void oom_timer_wrapper")]
assert poll.count("poll_finish(mp, &sample, budget, work_done);") == 1
assert poll.index("poll_finish(mp, &sample") < poll.index("napi_complete_done(napi,")
tx = src.split("static int txq_reclaim(", 1)[1].split("return reclaimed;", 1)[0]
assert re.search(r"if \(!WARN_ON\(!skb\)\) \{\s+#ifdef CONFIG_MV643XX_ETH_POLL_STATS\s+"
                 r"if \(!force\)\s+mp->poll_tx_skbs\+\+;\s+#endif\s+dev_consume_skb_any\(skb\)", tx)
prefix = r"""
#include <assert.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define CONFIG_MV643XX_ETH_POLL_STATS 1
typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define unlikely(x) (x)
#define likely(x) (x)
#define BIT(i) (1U << (i))
#define max(a,b) ((a) > (b) ? (a) : (b))
#define BUG() assert(0)
#define BUFFER_OWNED_BY_DMA BIT(31)
#define READ_ONCE(x) (x)
#define smp_load_acquire(p) (*(p))
#define container_of(p,t,field) ((t *)(p))
#define spin_lock_irqsave(l,f) do { assert(!*(l)); *(l) = 1; (f) = 0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l) && !(f)); *(l) = 0; } while (0)
#define fls(x) (32 - __builtin_clz((unsigned int)(x)))
struct mv643xx_poll_stats {
""" + stats + r"""
};
struct net_device { struct { unsigned long rx_dropped; } stats; };
struct napi_struct { int calls; };
struct rx_desc { unsigned int cmd_sts; };
struct rx_queue {
    int rx_desc_count, rx_curr_desc;
    struct rx_desc *rx_desc_area;
};
struct tx_queue { int ready; };
struct mv643xx_eth_private {
    struct napi_struct napi;
    struct net_device *dev;
    struct mv643xx_poll_stats poll_stats;
    int poll_rings_live, poll_tx_skbs, poll_lock;
    int oom, rx_oom, rxq_count, int_mask;
    u8 work_link, work_tx, work_tx_end, work_rx, work_rx_refill;
    struct rx_queue rxq[2];
    struct tx_queue txq[2];
};
static struct net_device dev;
static struct rx_desc desc[2];
static struct mv643xx_eth_private m;
static int ok, drops, fail;
static u64 ktime_get_ns(void) { static u64 t; return t += 50; }
static void del_timer(int *p) { *p = 0; }
static void mod_timer(int *p, int when) { *p = when; }
static int mv643xx_eth_collect_events(struct mv643xx_eth_private *mp) { return 0; }
static void handle_link_event(struct mv643xx_eth_private *mp) {}
static void txq_kick(struct tx_queue *q) { m.work_tx_end &= ~BIT(q - m.txq); }
static void txq_maybe_wake(struct tx_queue *q) {}
static int txq_reclaim(struct tx_queue *q, int budget, int force)
{
    int n = q->ready < budget ? q->ready : budget;
    assert(!force && budget <= 16);
    q->ready -= n;
    if (n < budget) m.work_tx &= ~BIT(q - m.txq);
    if (!q->ready && n) m.poll_tx_skbs++;
    return n;
}
static int rxq_process(struct rx_queue *q, int budget)
{
    assert(q->rx_desc_count == 1 && budget > 1);
    q->rx_desc_count = 0;
    m.work_rx &= ~BIT(q - m.rxq);
    m.work_rx_refill |= BIT(q - m.rxq);
    if (drops) m.dev->stats.rx_dropped++;
    return 1;
}
static int rxq_refill(struct rx_queue *q, int budget)
{
    int n = ok < budget ? ok : budget;
    ok -= n;
    if (n < budget) {
        if (fail) m.oom = 1;
        else m.work_rx_refill &= ~BIT(q - m.rxq);
    }
    return n;
}
static int napi_complete_done(struct napi_struct *napi, int work)
{
    assert(!m.poll_lock && work >= 0);
    napi->calls++;
    assert(m.poll_stats.complete_calls == napi->calls);
    return 0;
}
#define jiffies 10
#define HZ 100
#define wrlp(mp,reg,val) ((void)0)
"""
tests = r"""
static void reset(void)
{
    memset(&m, 0, sizeof(m));
    drops = ok = fail = 0;
    m.dev = &dev;
    m.rxq_count = 2;
    m.poll_rings_live = 1;
    for (int i = 0; i < 2; i++)
        m.rxq[i].rx_desc_area = &desc[i];
}
static void run(int budget, int result)
{
    struct mv643xx_poll_stats *s = &m.poll_stats;
    assert(mv643xx_eth_poll(&m.napi, budget) == result);
    assert(s->returned == s->link + s->tx_desc + s->rx_desc + s->refill_ok);
    assert(s->count == s->zero + s->repoll + s->complete_calls);
    assert(s->refill_attempts == s->refill_ok + s->refill_fail);
    assert(s->tx_skbs <= s->tx_desc && s->rx_gro <= s->rx_desc);
    assert(s->ns == s->count * 50 && s->max_ns == 50);
}
int main(void)
{
    struct mv643xx_poll_stats *s = &m.poll_stats;
    reset();
    m.work_tx = m.work_rx = m.rxq[0].rx_desc_count = 1;
    m.txq[0].ready = 64;
    run(64, 64);
    assert(s->tx_desc == 64 && s->tx_skbs == 1 && s->repoll == 1 && s->repoll_tx_only == 1);
    assert(s->repoll_no_rx == 1 && s->pending_rx == 1 && s->pending_tx == 1);
    assert(s->deferred_rx == 1 && s->ready_in == 1 && s->ready_out == 1);
    ok = 1;
    run(64, 2);
    assert(s->rx_desc == 1 && s->rx_gro == 1 && s->refill_ok == 1 && s->refill_calls == 1);
    assert(s->deferred_rx == 1 && s->complete_calls == 1 && s->tx_skbs == 1);
    reset();
    m.rxq[0].rx_desc_count = m.work_rx = drops = m.work_tx_end = m.work_link = 1;
    dev.stats.rx_dropped = ULONG_MAX;
    fail = 1;
    run(64, 2);
    assert(s->link == 1 && s->tx_kick == 1 && s->rx_desc == 1 && !s->rx_gro);
    assert(s->refill_attempts == 1 && s->refill_fail == 1 && s->pending_refill == 1 && m.rx_oom == 20);
    fail = 0;
    ok = 64;
    run(64, 64);
    assert(s->repoll_refill_only == 1 && s->pending_refill == 2 && !m.rx_oom);
    run(64, 0);
    assert(s->refill_calls == 6 && s->refill_attempts == 65);
    reset();
    m.work_rx_refill = 1;
    ok = 3;
    fail = 1;
    run(64, 3);
    assert(s->refill_attempts == 4 && s->refill_fail == 1 && s->refill_ok == 3);
    reset();
    m.rxq[1].rx_desc_count = 1;
    m.rxq[1].rx_desc_area = NULL;
    run(0, 0);
    assert(s->zero == 1 && !s->complete_calls && !s->repoll && !s->ready_in);
    m.poll_rings_live = 0;
    run(64, 0);
    assert(s->complete_calls == 1 && !s->ready_in);
    reset();
    m.rxq[1].rx_desc_count = 1;
    desc[1].cmd_sts = BUFFER_OWNED_BY_DMA;
    run(64, 0);
    assert(!s->ready_in && !s->ready_out);
    desc[1].cmd_sts = 0;
    run(64, 0);
    assert(s->ready_in == 1 && s->deferred_rx == 1 && !s->pending_rx);
    puts("ETH-00 host poll checks passed");
    return 0;
}
"""
with tempfile.TemporaryDirectory(dir=".") as d:
    exe = str(Path(d) / "fixture")
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Werror", "-x", "c",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie",
                    "-", "-o", exe], input=prefix + poll + tests, text=True, check=True)
    subprocess.run([exe], check=True, timeout=15)
