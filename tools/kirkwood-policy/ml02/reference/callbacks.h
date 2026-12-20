// SPDX-License-Identifier: GPL-2.0-only
// Included after the immutable C2 ring and stack fixtures, on the host only.
static int credit_cases(void)
{
    int original, tx, rx, refill, budget, transmit, packets, debt, raw, missed;
    unsigned fault;
    while (scanf("%d%d%d%d%d%d%d%d%d%d%u", &original, &tx, &rx, &refill,
                 &budget, &transmit, &packets, &debt, &raw, &missed, &fault) == 11) {
        reset_rx();
        holes(0, debt);
        if (transmit)
            add_tx(0, transmit);
        if (!raw)
            receive(0, packets);
        start();
        if (raw)
            receive(0, packets);
        if (missed)
            napi_schedule(&p.napi);
        fail_at = fault;
        while (p.napi.scheduled || p.rx_oom.due) {
            assert(polls < 512);
            if (p.rx_oom.due) {
                p.rx_oom.due = 0;
                oom_timer_wrapper(&p.rx_oom);
            }
            assert(p.napi.scheduled);
            ++polls;
            tx_start = txdone;
            rx_start = dev.stats.rx_packets;
            ref_start = refs;
            budget_now = budget;
            unsigned before = alloc_attempts;
            int req = completed, ack = accepts, mask = armed;
            int ret = original ? mv643xx_eth_poll(&p.napi, budget) :
                credit_poll(&p.napi, budget, tx, rx, refill);
            fail_at = 0;
            check_ring(0);
            assert(armed == completed && mapped == refs && barriers == 2 * mapped);
            assert(unmapped == dev.stats.rx_packets);
            assert(alloc_attempts - before == (unsigned)(refs - ref_start + !!p.oom));
            if (ret == budget)
                assert(mask == armed && p.napi.scheduled);
            else
                assert(ret == dev.stats.rx_packets - rx_start && reg[INT_MASK] == p.int_mask);
            printf("%d %d %d %d %d %u %d %d %d %d %d %d %d %d %d %d %d %d %d %d\n",
                   polls, ret, txdone - tx_start, dev.stats.rx_packets - rx_start,
                   refs - ref_start, alloc_attempts - before, completed - req,
                   accepts - ack, armed - mask, 128 - p.rxq[0].rx_desc_count,
                   p.work_tx, p.work_rx, p.work_rx_refill, !!p.rx_oom.due, p.oom,
                   !!(reg[INT_CAUSE] & INT_RX_0), !!reg[INT_CAUSE_EXT],
                   p.napi.scheduled, p.napi.missed, !reg[INT_MASK]);
            if (!budget)
                budget = 64;  // A distinct positive call tests recovery after zero.
        }
        assert(txdone == transmit && dev.stats.rx_packets == packets);
        assert(refs == packets + debt && p.rxq[0].rx_desc_count == 128);
        assert(!p.work_tx && !p.work_rx && !p.work_rx_refill);
        assert(!reg[INT_CAUSE_EXT] && !reg[INT_CAUSE] && !p.oom && !p.napi.missed);
        assert(reg[INT_MASK] == p.int_mask);
    }
    assert(feof(stdin));
    return 0;
}
