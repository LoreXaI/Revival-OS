#!/usr/bin/env python3
"""Exercise the exact counters and wrapper from each generated C source."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from endpoint import C0, RECEIVE, c0_delta, parse_ethtool
from overlay import FIELDS, HASHES

HERE = Path.cwd()
STUBS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define u32 uint32_t
#define u64 uint64_t
#define ETH_GSTRING_LEN 32
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define static_assert _Static_assert
#define INT_CAUSE 0x60
#define INT_CAUSE_EXT 0x64
#define INT_MASK 0x68
#define INT_MASK_EXT 0x6c
#define INT_RX 0x000003fc
#define INT_TX_END 0x07f80000
#define INT_EXT 2
#define INT_EXT_TX 0xff
#define INT_EXT_LINK_PHY 0x00110000
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define IRQ_OTHER 2
typedef int irqreturn_t;
#define spin_lock_irqsave(lock, flags) do { assert(!(*(lock))++); flags = 0; } while (0)
#define spin_unlock_irqrestore(lock, flags) do { assert((*(lock))-- == 1); assert(!flags); } while (0)
"""
STUB_BODY = r"""
struct mv643xx_eth_private {
    struct mv643xx_c0_stats c0_stats;
    unsigned c0_lock, nreads;
    u32 snapshot[4];
    irqreturn_t expected_result;
};
struct net_device {
    struct mv643xx_eth_private *mp;
};
static struct mv643xx_eth_private *netdev_priv(struct net_device *dev)
{
    return dev->mp;
}
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
static u32 rdlp(struct mv643xx_eth_private *mp, int offset)
{
    assert(mp->nreads < 4);
    assert(offset == INT_CAUSE + 4*(int)mp->nreads);
    return mp->snapshot[mp->nreads++];
}
#endif
static irqreturn_t mv643xx_c0_irq_body(int irq, void *dev_id)
{
    struct mv643xx_eth_private *mp = netdev_priv(dev_id);
    assert(irq == 30);
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
    assert(mp->nreads == 4);
#else
    assert(!mp->nreads);
#endif
    return mp->expected_result;
}
"""
CONTROLS = r"""
static void check_irq(struct net_device *dev, const u32 *regs, irqreturn_t outcome)
{
    struct mv643xx_eth_private *mp = netdev_priv(dev);
    memcpy(mp->snapshot, regs, sizeof(mp->snapshot));
    mp->nreads = 0;
    mp->expected_result = outcome;
    assert(mv643xx_eth_irq(30, dev) == outcome);
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
    assert(mp->nreads == 4);
#else
    assert(!mp->nreads);
#endif
}

int main(void)
{
    struct mv643xx_eth_private mp = {0};
    struct net_device dev = {&mp};
    struct mv643xx_c0_stats *stats = &mp.c0_stats;
    struct mv643xx_c0_poll poll = {0};
    u64 data[ARRAY_SIZE(mv643xx_c0_names)];

    const u32 active[] = {INT_EXT | INT_RX | INT_TX_END,
                          INT_EXT_TX | INT_EXT_LINK_PHY,
                          INT_EXT | INT_RX | INT_TX_END,
                          INT_EXT_TX | INT_EXT_LINK_PHY};
    const u32 masked[] = {INT_EXT | INT_RX, INT_EXT_TX, 0, 0};
    const u32 ext_only[] = {INT_EXT, 1u << 29, INT_EXT, 0x07};
    const u32 empty[] = {0, 0, INT_RX, 0};

    check_irq(&dev, active, IRQ_HANDLED);
    check_irq(&dev, masked, IRQ_NONE);
    check_irq(&dev, ext_only, IRQ_NONE);
    check_irq(&dev, ext_only, IRQ_HANDLED);
    check_irq(&dev, empty, IRQ_OTHER);
    assert(stats->irq_total == 5 && stats->irq_handled == 2);
    assert(stats->irq_none == 2 && stats->irq_other == 1);
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
    assert(stats->irq_snapshots == 5);
    assert(stats->irq_rx == 1 && stats->irq_tx == 1 && stats->irq_link == 1);
    assert(stats->irq_ext_only == 2 && stats->irq_no_cause == 1 && stats->irq_no_eligible == 4);
    assert(stats->irq_handled_ext_only == 1 && stats->irq_none_ext_only == 1);
    assert(stats->irq_main_masked == 1 && stats->irq_ext_masked == 2 && stats->irq_both_masked == 1);
#else
    assert(!stats->irq_snapshots && !stats->irq_rx && !stats->irq_tx && !stats->irq_link);
    assert(!stats->irq_no_cause && !stats->irq_ext_only && !stats->irq_no_eligible);
    assert(!stats->irq_main_masked && !stats->irq_ext_masked && !stats->irq_both_masked);
#endif
    mv643xx_c0_schedule(&mp);
    mv643xx_c0_poll_record(&mp, &poll, 0, 0);
    poll.tx = 5;
    mv643xx_c0_poll_record(&mp, &poll, 0, 0);
    poll.refill = 1;
    poll.kick = 1;
    poll.rx = 7;
    poll.link = 1;
    mv643xx_c0_poll_record(&mp, &poll, 8, 8);
    assert(stats->napi_schedule_calls == 1 && stats->napi_polls == 3 && !stats->napi_complete_calls);
    assert(stats->napi_zero_budget == 2 && stats->napi_repoll_requests == 1);
    assert(stats->poll_without_work == 1 && stats->tx_reclaimed == 10);
    assert(stats->rx_processed == 7 && stats->rx_refilled == 1);
    assert(stats->tx_kick_attempts == 1 && stats->link_serviced == 1);
    mv643xx_c0_poll_record(&mp, &poll, 8, 7);
    assert(stats->napi_complete_calls == 1);
    mv643xx_c0_get_stats(&mp, data);
    assert(!memcmp(data, stats, sizeof(data)));
    return 0;
}
"""


def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


class Counters(unittest.TestCase):
    def test_bench_endpoints(self):
        receive = [f"    {name}: 0" for name in sorted(RECEIVE)]
        diagnostic = [f"    {name}: 0" for name in sorted(C0)]
        self.assertEqual(parse_ethtool(receive, False), dict.fromkeys(RECEIVE, 0))
        before = parse_ethtool(receive + diagnostic, True)
        next_poll = "    c0_napi_polls: 4294967297"
        after = parse_ethtool(receive + [
            next_poll if "napi_polls:" in line else line for line in diagnostic
        ], True)
        self.assertEqual(c0_delta(before, after)["c0_napi_polls"], 4294967297)
        with self.assertRaisesRegex(ValueError, "regressed"):
            c0_delta(after, before)
        for rows, reason in (
            (diagnostic[:-1], "missing"),
            (diagnostic + diagnostic[:1], "duplicate"),
            (diagnostic + ["c0_unexpected: 0"], "unexpected"),
            (diagnostic + ["c0_unexpected: -1"], "malformed"),
            (["c0_irq_snapshots: 1" if "irq_snapshots:" in line else line
              for line in diagnostic], "snapshots disabled"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                parse_ethtool(receive + rows, True)
        with self.assertRaisesRegex(ValueError, "unexpected"):
            parse_ethtool(receive + diagnostic, False)

    def test_driver_wrappers(self):
        for variant in HASHES:
            with self.subTest(variant=variant):
                source = (HERE / variant / 'mv643xx_eth.c').read_text()
                types = section(source, 'struct mv643xx_c0_irq {', '\n#endif')
                hooks = section(source, 'static const char mv643xx_c0_names', '\n#endif\n\n/* rxq/txq')
                wrapper = section(source, '#undef mv643xx_eth_irq', '\n#endif\n\nstatic void handle_link_event')
                self.assertEqual(len([s for s in FIELDS if f'"c0_{s}"' in hooks]), len(FIELDS))
                with tempfile.TemporaryDirectory() as work:
                    test = Path(work)/'test.c'
                    test.write_text(STUBS + types + STUB_BODY + hooks + "\n" + wrapper + CONTROLS)
                    for extra in ([], ['-DCONFIG_MV643XX_ETH_IRQ_DIAG_MMIO=1']):
                        exe = test.with_suffix('')
                        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                                        '-fsanitize=undefined','-fno-sanitize-recover=all',*extra,'-o',exe,test],check=True)
                        subprocess.run([exe],check=True)


if __name__ == '__main__':
    unittest.main()
