// SPDX-License-Identifier: GPL-2.0-only
// Compile only in a temporary directory with the original C2 host fixtures.
#include "ring.h"

int main(void)
{
    int budget, transmit, packets, debt, raw, extra_tx, extra_rx, repeat;
    unsigned fault;
    while (scanf("%d%d%d%d%d%d%d%d%u", &budget, &transmit, &packets, &debt,
                 &raw, &extra_tx, &extra_rx, &repeat, &fault) == 9) {
        reset_rx();
        holes(0, debt);
        if (transmit)
            add_tx(0, transmit);
        if (!raw)
            receive(0, packets);
        start();
        if (raw)
            receive(0, packets);
        fail_at = fault;
        while (p.napi.scheduled || p.rx_oom.due) {
            assert(polls < 512);
            if (p.rx_oom.due) {
                p.rx_oom.due = 0;
                oom_timer_wrapper(&p.rx_oom);
            }
            if (polls && polls <= repeat) {
                if (extra_tx)
                    add_tx(0, extra_tx);
                receive(0, extra_rx);
            }
            ++polls;
            tx_start = txdone;
            rx_start = dev.stats.rx_packets;
            ref_start = refs;
            budget_now = budget;
            unsigned before = alloc_attempts;
            int requests = completed, accepted = accepts, rearms = armed;
            int ret = mv643xx_eth_poll(&p.napi, budget);
            fail_at = 0;
            check_ring(0);
            printf("%d %d %d %d %d %u %d %d %d %d %d %d %d %d %d %d %d\n",
                   polls, ret, txdone - tx_start, dev.stats.rx_packets - rx_start,
                   refs - ref_start, alloc_attempts - before, completed - requests,
                   accepts - accepted, armed - rearms, 128 - p.rxq[0].rx_desc_count, p.work_tx, p.work_rx,
                   p.work_rx_refill, !!p.rx_oom.due, p.oom, first_rx == polls,
                   !!(reg[INT_CAUSE] & INT_RX_0));
        }
        assert(polls > repeat);
    }
    assert(feof(stdin));
}
