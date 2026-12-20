/* Sequential C2 host fixture. No hardware and no interrupts on the host. */
#include <limits.h>
#include "ring.h"

static int turn(void)
{
    ++polls;
    budget_now = 64;
    tx_start = txdone;
    rx_start = dev.stats.rx_packets;
    ref_start = refs;
    return mv643xx_eth_poll(&p.napi, budget_now);
}

int main(void)
{
    for (int late = 0; late <= 1; ++late) {
        reset_rx();
        holes(0, 1);
        add_tx(0, 0);
        start();
        napi_schedule(&p.napi);
        assert(turn() == 0 && refs == 1 && last_done == 0);
        assert(completed == 1 && !accepts && missed_polls == 1);
        assert(p.napi.scheduled && armed == !GUARDED);
        assert(reg[INT_MASK] == (GUARDED ? 0 : p.int_mask));
        /* Latch a cause without dispatching a second hardware IRQ. */
        receive(0, late);
        assert(turn() == late && completed == 2 && accepts == 1);
        assert(armed == 2 - GUARDED && reg[INT_MASK] == p.int_mask);
        assert(!p.napi.scheduled && !reg[INT_CAUSE] && !reg[INT_CAUSE_EXT]);
        assert(unmapped == late && refs == 1 + late);
        check_ring(0);
        printf("guarded=%d late=%d complete=%d accepted=%d rearmed=%d rx=%d\n",
               GUARDED, late, completed, accepts, armed, unmapped);
    }
}
