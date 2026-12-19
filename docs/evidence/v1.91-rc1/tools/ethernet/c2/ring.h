// Common host harness for C2 and subsequent refill experiments.
#include "host.h"

static void reset_rx(void)
{
    reset();
    barriers = mapped = unmapped = 0;
    fail_at = map_error_at = 0;
    for (int i = 0; i < 8; ++i) {
        for (int j = 0; j < 128; ++j) {
            live[i][j] = true;
            buffers[i][j] = &slots[i][j];
            rx[i][j].buf_ptr = address(i, j);
            rx[i][j].buf_size = sizeof(mock_skb.data);
        }
    }
}

// Create a deficit before the first RX injection. Consumer points past
// the holes and the producer starts at slot zero.
static void holes(int i, int n)
{
    assert(n >= 0 && n <= 128 && p.rxq[i].rx_desc_count == 128);
    for (int j = 0; j < n; ++j) {
        live[i][j] = false;
        buffers[i][j] = NULL;
        rx[i][j].cmd_sts = 0;
    }
    p.rxq[i].rx_curr_desc = n % 128;
    p.rxq[i].rx_desc_count -= n;
    if (n)
        p.work_rx_refill |= BIT(i);
}

static void receive(int i, int n)
{
    struct rx_queue *q = &p.rxq[i];

    assert(n >= 0 && n <= q->rx_desc_count);
    for (int k = 0; k < n; ++k) {
        int j = (q->rx_curr_desc + k) % 128;
        assert(live[i][j] && (rx[i][j].cmd_sts & BUFFER_OWNED_BY_DMA));
        rx[i][j].cmd_sts = RX_FIRST_DESC | RX_LAST_DESC;
        rx[i][j].byte_cnt = 64;
    }
    if (n)
        reg[INT_CAUSE] |= INT_RX_0 << i;
}

static void check_ring(int i)
{
    int occupied = 0;

    for (int j = 0; j < 128; ++j) {
        assert(live[i][j] == !!buffers[i][j]);
        assert(live[i][j] || !(rx[i][j].cmd_sts & BUFFER_OWNED_BY_DMA));
        occupied += live[i][j];
    }
    assert(occupied == p.rxq[i].rx_desc_count);
    assert((p.rxq[i].rx_curr_desc + occupied) % 128 == p.rxq[i].rx_used_desc);
}

static int step(int budget, unsigned max_attempts)
{
    int before = armed;
    unsigned start_attempts = alloc_attempts;

    ++polls;
    tx_start = txdone;
    rx_start = dev.stats.rx_packets;
    ref_start = refs;
    budget_now = budget;
    initial = !!(p.work_link && budget);
    int ret = mv643xx_eth_poll(&p.napi, budget);
    int work = dev.stats.rx_packets - rx_start + initial;
    unsigned attempts = alloc_attempts - start_attempts;
    assert(work <= budget && ret <= budget && ret >= work);
    assert(txdone - tx_start <= (budget ? 64 : 0));
    assert(attempts <= (budget ? max_attempts : 0));
    assert(attempts == (unsigned)(refs - ref_start + !!p.oom));
    assert(mapped == refs && unmapped == dev.stats.rx_packets && barriers == 2 * mapped);
    assert(armed == completed);
    if (ret == budget)
        assert(before == armed && (!budget || p.napi.scheduled));
    else
        assert(ret == work && armed == before + 1 && reg[INT_MASK] == p.int_mask);
    return ret;
}
