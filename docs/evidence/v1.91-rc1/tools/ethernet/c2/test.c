// Real C2 poll, collect, IRQ, ring helpers, NAPI completion and retry callback.
// timer delivery, interrupts, DMA and queues are mocked by the host harness.
#include <limits.h>
#include "ring.h"

static void retry(void)
{
    assert(p.oom && p.rx_oom.due == 20 && !p.napi.scheduled);
    p.rx_oom.due = 0;
    oom_timer_wrapper(&p.rx_oom);
    assert(p.napi.scheduled);
}

static void matrix(void)
{
    int budget, transmit, receive_count, debt, failure;
    int cases = 0, callbacks = 0, longest = 0;

    while (scanf("%d%d%d%d%d", &budget, &transmit, &receive_count, &debt, &failure) == 5) {
        ++cases;
        reset_rx();
        holes(0, debt);
        add_tx(0, transmit);
        receive(0, receive_count);
        start();
        assert(step(0, 64) == 0 && !alloc_attempts && !txdone && !unmapped && !armed);
        fail_at = failure;
        int n = 0;
        do {
            int ret, t, r, a, ok, d, oom, timer, wtx, wrx, wref;
            assert(scanf("%d%d%d%d%d%d%d%d%d%d%d", &ret, &t, &r, &a, &ok, &d,
                         &oom, &timer, &wtx, &wrx, &wref) == 11);
            unsigned before = alloc_attempts;
            if (p.rx_oom.due)
                retry();
            assert(++n <= 512 && p.napi.scheduled);
            ++callbacks;
            assert(step(budget, 64) == ret);
            fail_at = 0;
            assert(txdone - tx_start == t && dev.stats.rx_packets - rx_start == r);
            assert(alloc_attempts - before == (unsigned)a && refs - ref_start == ok);
            assert(p.rxq[0].rx_desc_count == 128 - d);
            assert(p.oom == oom && !!p.rx_oom.due == timer);
            assert(p.work_tx == wtx && p.work_rx == wrx && p.work_rx_refill == wref);
            assert(p.napi.scheduled == (ret == budget));
            check_ring(0);
        } while (p.napi.scheduled || p.rx_oom.due);
        assert(!p.oom && !p.work_tx && !p.work_rx && !p.work_rx_refill);
        assert(txdone == transmit && freed == transmit && unmapped == receive_count);
        assert(refs == receive_count + debt && p.rxq[0].rx_desc_count == 128);
        if (n > longest) longest = n;
    }
    assert(feof(stdin) && cases == 8575);
    printf("C2/model: %d workloads, %d positive callbacks, longest %d\n",
           cases, callbacks, longest);
}

static void saturation(void)
{
    // One full RX budget each time, initially zero or 64 holes.
    for (int debt = 0; debt <= 64; debt += 64) {
        reset_rx();
        holes(0, debt);
        for (int n = 0; n < 4096; ++n) {
            receive(0, 64);
            add_tx(0, 64);
            if (!n) start();
            assert(step(64, 64) == 64 && !completed);
            assert(txdone - tx_start == 64 && refs - ref_start == 64);
            assert(dev.stats.rx_packets - rx_start == 64);
            assert(p.rxq[0].rx_desc_count == 128 - debt);
            check_ring(0);
        }
        // A stale RX or TX cause may remain after the final batch.
        int extra = 0;
        while (p.napi.scheduled) {
            assert(++extra <= 2);
            step(64, 64);
        }
        assert(extra == 1 + debt / 64 && completed == 1);
        assert(refs == 64 * 4096 + debt && p.rxq[0].rx_desc_count == 128);
        check_ring(0);
    }
    printf("C2 full budget: 4096 polls each with debt 0/64, drained in 1/2 more\n");
}

static void queues(void)
{
    // Shared refill quota, exact boundary split 13 + 51. A real failure
    // consumes the last attempt and gates the whole port until retry.
    for (int failure = 0; failure <= 64; ++failure) {
        reset_rx();
        holes(7, 13);
        holes(0, 65);
        add_tx(0, 0);
        start();
        fail_at = failure;
        if (failure) {
            assert(step(64, 64) == 0 && p.oom && !p.napi.scheduled);
            assert(alloc_attempts == (unsigned)failure && refs == failure - 1);
            retry();
        } else {
            assert(step(64, 64) == 64 && refs == 64 && !completed);
        }
        assert(p.rxq[7].rx_desc_count == 115 + min(refs, 13));
        assert(p.rxq[0].rx_desc_count == 63 + refs - min(refs, 13));
        check_ring(0);
        check_ring(7);
        while (p.napi.scheduled) {
            assert(polls <= 3);
            step(64, 64);
        }
        assert(refs == 78 && !p.work_rx_refill && !p.rx_oom.due);
        check_ring(0);
        check_ring(7);
    }

    reset_rx();
    holes(0, 1);
    receive(0, 1);
    for (int n = 0; n < 4096; ++n) {
        receive(7, 64);
        if (!n) start();
        assert(step(64, 64) == 64 && p.rxq[0].rx_desc_count == 127);
        assert((p.work_rx & 1) && (p.work_rx_refill & 1));
        assert(refs == 64 * (n + 1) && unmapped == refs);
        check_ring(7);
    }
    assert(step(64, 64) == 1 && refs - ref_start == 2 && completed == 1);
    check_ring(0);

    // With only TX on q7, q0's previously assigned RX can progress. A new
    // raw RX held in the MAC waits for the next collect after the last TX.
    for (int raw = 0; raw <= 1; ++raw) {
        reset_rx();
        for (int n = 0; n < 4096; ++n) {
            add_tx(7, 64);
            if (!n) {
                if (!raw) receive(0, 1);
                start();
                if (raw) receive(0, 1);
            }
            assert(step(64, 64) == 64 && !completed);
            assert(unmapped == !raw && refs == !raw);
            assert(!!(reg[INT_CAUSE] & INT_RX_0) == raw);
        }
        assert(step(64, 64) == raw && refs == 1 && completed == 1);
        check_ring(0);
    }
    printf("C2 q7/q0: 65 shared-credit cases and three 4096-poll service traces\n");
}

static void failures(void)
{
    reset_rx();
    holes(1, 65);
    receive(0, 1);
    add_tx(1, 65);
    start();
    fails = 1;
    for (unsigned n = 0; n < 256; ++n) {
        assert(step(64, 64) == (!n ? 64 : 0));
        assert(alloc_attempts == n + 1 && !refs && p.oom);
        if (n) retry();
        else assert(p.napi.scheduled && !p.rx_oom.due);
    }
    fails = 0;
    assert(step(64, 64) == 64 && refs == 64 && !p.oom);
    assert(step(64, 64) == 0 && refs == 66 && !p.work_rx_refill);
    check_ring(0);
    check_ring(1);

    // Exhaust both credits on a full poll, failing the very last attempt.
    reset_rx();
    holes(0, 64);
    receive(0, 64);
    add_tx(0, 65);
    start();
    fail_at = 64;
    assert(step(64, 64) == 64 && p.oom && !p.rx_oom.due && refs == 63);
    assert(txdone == 64 && p.work_tx && p.rxq[0].rx_desc_count == 63);
    assert(step(0, 64) == 0 && !p.oom && !completed && refs == 63);
    fails = 1;
    assert(step(64, 64) == 0 && txdone == 65 && p.oom && p.rx_oom.due);
    // Inherited r4 negative control: a direct zero-budget invocation
    // cancels the existing timer, but cannot repair the outstanding slots.
    assert(step(0, 64) == 0 && !p.oom && !p.rx_oom.due && !p.napi.scheduled);
    assert(p.work_rx_refill && completed == 1);
    check_ring(0);
    printf("C2 OOM: 256 failures, 255 timer deliveries, 2 recovery polls; zero cancels retry\n");
}

static void lifecycle(void)
{
    reset_rx();
    holes(0, 1);
    add_tx(0, 0);
    start();
    napi_schedule(&p.napi);
    assert(step(64, 64) == 0 && refs == 1 && last_done == 0);
    assert(!accepts && armed == 1 && missed_polls == 1);
    assert(step(64, 64) == 0 && accepts == 1 && armed == 2);

    reset_rx();
    receive(0, 1);
    rx[0][0].cmd_sts |= ERROR_SUMMARY;
    start();
    assert(step(64, 64) == 1 && dev.stats.rx_dropped == 1 && refs == 1);
    check_ring(0);

    // TX_END and link take their original paths at nonzero budget.
    reset_rx();
    add_tx(0, 65);
    reg[INT_CAUSE] |= INT_TX_END_0;
    reg[INT_CAUSE_EXT] |= INT_EXT_LINK_PHY;
    reg[PORT_STATUS] = 0;
    holes(0, 1);
    start();
    assert(step(0, 64) == 0 && p.work_tx_end && p.work_link && !forced);
    assert(step(1, 64) == 1 && forced == 65 && !txdone && refs == 1);
    assert(step(64, 64) == 0 && !p.work_tx_end && !p.work_link);
    printf("C2 MISSED: rearm after refusal retained; discarded RX, link and TX_END OK\n");
}

// Sequential stop mocks. Assert ownership at the teardown boundaries.
// These checks cannot reproduce races against an in-flight IRQ or DMA.
static int released, shutdown_phase;
static void disable_poll(void)
{
    assert(!reg[INT_MASK] && !reg[INT_MASK_EXT] && shutdown_phase == 0);
    p.napi.scheduled = false;
    shutdown_phase = 1;
}

static void cancel_timer(struct timer_list *t)
{
    if (t == &p.rx_oom) {
        assert(shutdown_phase == 1);
        shutdown_phase = 2;
    } else {
        assert(t == &p.mib_counters_timer && shutdown_phase == 4);
        shutdown_phase = 5;
    }
    t->due = 0;
}

#undef dev_consume_skb_any
#define dev_consume_skb_any(s) do { assert(shutdown_phase == 5); ++released; } while (0)
#define udelay(usec) abort()
#define napi_disable(n) disable_poll()
#define del_timer_sync(t) cancel_timer(t)
#define phy_stop(phy) abort()
#define free_irq(...) do { assert(shutdown_phase == 2 && !dev->up); shutdown_phase = 3; } while (0)
#define port_reset(mp) do { assert(shutdown_phase == 3); shutdown_phase = 4; } while (0)
#define mv643xx_eth_get_stats(dev) ((void)0)
#define mib_counters_update(mp) ((void)0)
#define txq_deinit(q) assert(!(q)->tx_desc_count)
#define iounmap(ptr) ((void)0)
#define dma_free_coherent(...) ((void)0)
#define kfree(ptr) ((void)0)
#include "stop.h"

static void inherited(void)
{
    // Reproduce the first rxq_refill call of open on an empty queue. A
    // short initial allocation can leave no work bit for the timer poll.
    reset_rx();
    holes(0, 128);
    p.work_rx_refill = 0;
    fail_at = 2;
    assert(rxq_refill(&p.rxq[0], INT_MAX) == 1 && p.oom && !p.work_rx_refill);
    p.rx_oom.due = 20;
    retry();
    assert(step(64, 64) == 0 && !p.oom && !p.rx_oom.due);
    assert(p.rxq[0].rx_desc_count == 1 && alloc_attempts == 2);
    check_ring(0);

    // One map returns the synthetic error sentinel. Stock r4 fails to check
    // it and publishes that address. End this case before reusing the slot.
    reset_rx();
    receive(0, 1);
    start();
    map_error_at = 1;
    budget_now = 64;
    tx_start = rx_start = ref_start = 0;
    assert(mv643xx_eth_poll(&p.napi, budget_now) == 1);
    assert(!p.oom && !mapped && refs == 1 && p.rxq[0].rx_desc_count == 128);
    assert(rx[0][0].buf_ptr == UINT32_MAX && (rx[0][0].cmd_sts & BUFFER_OWNED_BY_DMA));

    for (int oom = 0; oom <= 1; ++oom) {
        reset_rx();
        released = shutdown_phase = 0;
        reg[INT_MASK_EXT] = INT_EXT_TX | INT_EXT_LINK_PHY;
        receive(0, 64);
        start();
        fails = oom;
        assert(step(64, 64) == 64 && p.napi.scheduled);
        if (oom)
            assert(step(64, 64) == 0 && p.rx_oom.due && !p.napi.scheduled);
        assert(!mv643xx_eth_stop(&dev));
        assert(!p.rx_oom.due && !p.napi.scheduled && shutdown_phase == 5);
        assert(released == 1024 - oom * 64);
        int still_mapped = 0;
        for (int i = 0; i < 8; ++i) {
            assert(!p.rxq[i].rx_desc_count);
            for (int j = 0; j < 128; ++j)
                still_mapped += live[i][j];
        }
        assert(still_mapped == released);
    }
    printf("C2 inherited controls: initial holes without retry bit, failed map published; stop releases SKBs without RX unmap\n");
}

int main(void)
{
    matrix();
    saturation();
    queues();
    failures();
    lifecycle();
    inherited();
    return 0;
}
