/* Compiled with the pinned Orion model, exact NAPI, driver and NETPOLL excerpts. */
#include "orion-shim.h"
static int traces;
#define NAPI_STATE_NPSVC 0
#define test_and_set_bit(i,p) ((*(p) & BIT(i)) ? 1 : (*(p) |= BIT(i), 0))
#define clear_bit(i,p) (*(p) &= ~BIT(i))
#define WARN_ONCE(x,...) assert(!(x))
#define trace_napi_poll(n,w,b) do { assert(!(w) && !(b)); ++traces; } while (0)
#include "netpoll.h"

int main(void)
{
    dev.irq = ETH_IRQ;
    port = (struct mv643xx_eth_private) {
        .rxq_count = 1, .txq_count = 1,
        .int_mask = INT_EXT | INT_RX_0 | INT_TX_END_0,
    };
    mask[MAIN].visible = mask[MAIN].written = port.int_mask;
    mask[EXT].visible = mask[EXT].written = KNOWN_EXT;
    port.napi.poll = mv643xx_eth_poll;
    mv643xx_eth_netpoll(&dev);
    assert(mask[MAIN].written == port.int_mask && !port.napi.scheduled);
    inject(RX | TX);
    mv643xx_eth_netpoll(&dev);
    assert(mask[MAIN].written == port.int_mask && port.napi.scheduled);
    assert(port.work_rx && port.work_tx);

    port.oom = 1;
    port.rx_oom.due = clock_tick + 100;
    unsigned due = port.rx_oom.due;
    port.work_rx_refill = 1;
    port.napi.state = 1;
    poll_one_napi(&port.napi);
    assert(traces == 0 && port.napi.state && port.oom && port.rx_oom.due == due);
    port.napi.state = 0;
    poll_one_napi(&port.napi);
    assert(traces == 1 && !port.napi.state);
    assert(!!port.oom == RETRY && port.rx_oom.due == (RETRY ? due : 0));
    assert(!served && port.work_rx && port.work_tx && port.work_rx_refill);
    assert(port.napi.scheduled && !counts.tx_done && !counts.rx_done);
    printf("%d\n", RETRY);
    return 0;
}
