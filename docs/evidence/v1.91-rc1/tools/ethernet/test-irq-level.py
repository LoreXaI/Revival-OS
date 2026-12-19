#!/usr/bin/env python3
"""Compare two hypothetical IRQ level functions using the actual driver handlers.

Usage: python3 test-irq-level.py PATH_TO_VERIFY_LAB_OUTPUT/artifacts

The host reevaluates the line eight times for a single injected event.
"main" gates every event through the main mask. "main+ext" also asserts
the line for an enabled extended cause, independently of the main mask.
Eight is an arbitrary bound. The fixture cannot identify the real wiring
or the delay before NAPI runs. It omits MMIO latency and the IRQ chip.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile


HOST = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
typedef enum { IRQ_NONE, IRQ_HANDLED } irqreturn_t;
struct net_device { int unused; };
struct napi_struct { unsigned schedules; };
struct mv643xx_eth_private {
    bool port_up, irq_lock;
    int txq_count;
    u32 int_mask;
    uint8_t work_tx_end, work_rx, work_link, work_tx;
    struct napi_struct napi;
};
static struct mv643xx_eth_private port;
static u32 reg[256];
#define netdev_priv(dev) ((void)(dev), &port)
#define spin_lock_irqsave(l,f) do { assert(!*(l)); *(l) = true; (f) = 0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(*(l) && !(f)); *(l) = false; } while (0)
#define unlikely(x) (x)
#define GENMASK(h,l) ((1u << ((h)+1)) - (1u << (l)))
#define napi_schedule(n) (++(n)->schedules)
#define rdlp(mp,addr) reg[addr]
#define wrlp(mp,addr,v) wr(addr,v)

/* Same instantaneous writes and write-zero-to-clear rule as poll/host.c.
 * Stock and ETH00 may write the mask outside the later irq_lock.
 */
static void wr(unsigned addr, u32 v)
{
    if (addr == INT_MASK || addr == INT_MASK_EXT) {
        reg[addr] = v;
    } else {
        assert(addr == INT_CAUSE || addr == INT_CAUSE_EXT);
        reg[addr] &= v;
        if (addr == INT_CAUSE_EXT && !reg[addr])
            reg[INT_CAUSE] &= ~INT_EXT;
    }
}
"""

CASES = r"""
static bool asserted(bool independent_ext)
{
    return (reg[INT_CAUSE] & reg[INT_MASK]) ||
           (independent_ext && (reg[INT_CAUSE_EXT] & reg[INT_MASK_EXT]));
}

static void run(bool independent_ext, u32 cause, bool collect_early, int expected)
{
    struct net_device dev = {0};
    int entries = 0, handled = 0;
    port = (struct mv643xx_eth_private) {
        .port_up = true, .txq_count = 1,
        .int_mask = INT_EXT | INT_RX_0 | INT_TX_END_0
    };
    memset(reg, 0, sizeof reg);
    reg[INT_MASK] = port.int_mask;
    reg[INT_MASK_EXT] = INT_EXT_LINK_PHY | INT_EXT_TX;
    reg[INT_CAUSE] = cause;
    reg[INT_CAUSE_EXT] = cause == INT_EXT ? 1 : 0;  /* TX queue 0 */

    for (int i = 0; i < 8; ++i) {
        if (!asserted(independent_ext))
            continue;
        irqreturn_t ret = mv643xx_eth_irq(1, &dev);
        assert(ret == (entries ? IRQ_NONE : IRQ_HANDLED));
        ++entries;
        handled += ret == IRQ_HANDLED;
        assert(!port.irq_lock && !reg[INT_MASK]);
        if (collect_early && entries == 1)
            mv643xx_eth_collect_events(&port);
    }
    assert(entries == expected && handled == 1 && port.napi.schedules == 1);
    if (!collect_early)
        mv643xx_eth_collect_events(&port);
    assert(!reg[INT_CAUSE] && !reg[INT_CAUSE_EXT]);
    assert(port.work_tx == (cause == INT_EXT));
    assert(port.work_rx == (cause == INT_RX_0));
    assert(port.work_tx_end == (cause == INT_TX_END_0));
    printf(" %d/%d/%u", entries, handled, port.napi.schedules);
}

int main(void)
{
    for (int mode = 0; mode < 2; ++mode) {
        printf("%s %s", STAGE, mode ? "main+ext" : "main");
        run(mode, INT_EXT, false, mode && DEFERRED_ACK ? 8 : 1);
        run(mode, INT_EXT, true, 1);
        run(mode, INT_RX_0, false, 1);
        run(mode, INT_TX_END_0, false, 1);
        puts("");
    }
    return 0;
}
"""


def fixture(source):
    first = source.index("#define TXQ_COMMAND")
    definitions = source[first:source.index("#define TX_FIFO_URGENT_THRESHOLD", first)]
    start = re.search(r"^static (?:int|void) mv643xx_eth_collect_events\(", source, re.M)
    if not start:
        raise ValueError("missing event collector")
    handlers = source[start.start():source.index("static void handle_link_event(", start.end())]
    return definitions + HOST + handlers + CASES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    args = parser.parse_args()
    print("stage model TX0 TX0-early-collect RX0 TX_END0 (entries/handled/schedules)", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "irq-level"
        for stage in ("stock", "eth00", "eth01", "eth02", "eth03", "eth04"):
            source = (args.artifacts / (stage + "-off") / "mv643xx_eth.c").read_text()
            if stage != "stock":
                other = (args.artifacts / (stage + "-on") / "mv643xx_eth.c").read_text()
                if source != other:
                    raise ValueError(f"{stage} on/off sources differ")
            deferred = int(stage not in ("stock", "eth00"))
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", "-O1",
                            "-fsanitize=undefined", "-fno-sanitize-recover=all",
                            f'-DSTAGE="{stage}"', f"-DDEFERRED_ACK={deferred}",
                            "-x", "c", "-", "-o", binary],
                           input=fixture(source), text=True, check=True)
            subprocess.run([binary], check=True, timeout=10)


if __name__ == "__main__":
    main()
