#include "ring.h"

static void continuous_rx(void)
{
    for (int initial_holes = 0; initial_holes <= 64; ++initial_holes) {
        int deficit = initial_holes;

        reset_rx();
        holes(0, deficit);
        assert(step(0, 0) == 0);
        assert(p.rxq[0].rx_desc_count == 128 - deficit);
        for (int turn = 0; turn < 8; ++turn) {
            int extra = C3 ? min(16, deficit) : 0;
            unsigned before = alloc_attempts;

            receive(0, 64);
            if (!turn)
                start();
            assert(step(64, 64 + extra) == 64);
            assert(dev.stats.rx_packets == (turn + 1) * 64);
            assert(alloc_attempts - before == (unsigned)(64 + extra));
            deficit -= extra;
            assert(p.rxq[0].rx_desc_count == 128 - deficit);
            check_ring(0);
        }
        assert(deficit == (C3 ? 0 : initial_holes));
        if (deficit == 64)
            assert(step(64, 64) == 64);
        assert(step(64, 64) == 0);
        assert(p.rxq[0].rx_desc_count == 128);
        check_ring(0);
    }
}

static void shared_credit(void)
{
    reset_rx();
    holes(0, 6);
    holes(7, 7);
    receive(7, 64);
    start();
    assert(step(64, C3 ? 77 : 64) == 64);
    assert(p.rxq[0].rx_desc_count == (C3 ? 128 : 122));
    assert(p.rxq[7].rx_desc_count == (C3 ? 128 : 121));
    assert(alloc_attempts == (C3 ? 77u : 64u));
    check_ring(0);
    check_ring(7);
}

static void short_rx(void)
{
    reset_rx();
    holes(0, 64);
    receive(0, 9);
    start();
    assert(step(64, 64) == 64);
    assert(alloc_attempts == 64 && p.rxq[0].rx_desc_count == 119);
    assert(step(64, 64) == 0);
    assert(alloc_attempts == 73 && p.rxq[0].rx_desc_count == 128);
    check_ring(0);
}

static void link_only(void)
{
    reset_rx();
    holes(0, 96);
    add_tx(0, 0);
    start();
    p.work_link = 1;
    assert(step(1, 64) == 1);
    assert(!p.work_link && alloc_attempts == 64);
    assert(p.rxq[0].rx_desc_count == 96);
    assert(step(64, 64) == 0);
    assert(p.rxq[0].rx_desc_count == 128);
    check_ring(0);
}

static void allocation_failures(void)
{
    for (unsigned attempt = 64; attempt <= 80; ++attempt) {
        unsigned tried = C3 ? attempt : min(attempt, 64u);

        reset_rx();
        holes(0, 64);
        receive(0, 64);
        start();
        fail_at = attempt;
        assert(step(64, C3 ? 80 : 64) == 64);
        assert(alloc_attempts == tried);
        assert(p.oom == (attempt == tried));
        assert(p.rxq[0].rx_desc_count == (int)tried - !!p.oom);
        check_ring(0);

        fail_at = 0;
        for (int turn = 0; turn < 3; ++turn)
            if (step(64, 64) < 64)
                break;
        assert(p.rxq[0].rx_desc_count == 128 && !p.oom);
        assert(completed == 1 && armed == 1);
        check_ring(0);
    }
}

int main(void)
{
    continuous_rx();
    shared_credit();
    short_rx();
    link_only();
    allocation_failures();
    printf("C%d: 65 sustained RX cases, shared credit, short RX, link, 17 fault positions\n",
           C3 ? 3 : 2);
}
