/* SPDX-License-Identifier: GPL-2.0-only */
/* Deterministic wrap and loss tests. No system time, MMIO or physical IRQ. */
#include <stdio.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
typedef unsigned long long u64;
typedef uint32_t u32;
struct net_device { int ifindex; };
struct napi_struct { int dummy; };
struct mv643xx_eth_private {
    struct net_device *dev;
    struct napi_struct napi;
    unsigned work_rx, work_tx, work_rx_refill, work_tx_end, oom;
};
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define likely(p) (p)
#define unlikely(p) (p)
#define READ_ONCE(p) (p)
#define CONFIG_MV643XX_ETH_T0
static int bh;
#define local_bh_disable() assert(!bh++)
#define local_bh_enable() assert(bh-- == 1)
#define ktime_get_ns unused_clock
#include "t0-host.h"
#undef ktime_get_ns
struct clocksource { u64 mask; };
static struct { u32 reg; } fake;
#define to_mmio_clksrc(c) (&fake)
#define readl_relaxed(r) (r)
#include "mmio.inc"
static struct clocksource cs={ UINT32_MAX };
static u64 exact, extended;
static u32 last;
static unsigned calls, extra, wraps;
static void advance(u32 delta)
{
    u32 cycle;
    exact+=delta;
    fake.reg=~(u32)exact;
    cycle=clocksource_mmio_readl_down(&cs);
    wraps+=cycle<last;
    extended+=(u32)(cycle-last);
    assert(extended==exact);
    last=cycle;
}
static u64 ktime_get_ns(void)
{
    advance(++calls==5 ? extra : 1);
    return extended*5;
}
#include "t0.inc"

int main(void)
{
    static const unsigned rows[][2]={{0,1},{255,1},{256,1},{257,1},
        {1027,3},{1027,5},{1027,UINT32_MAX}};
    static const unsigned pairs[]={0,1,2,1,13};
    struct net_device dev[2]={{17},{19}};
    struct mv643xx_eth_private mp={.dev=dev,.oom=1};
    char buf[PAGE_SIZE];
    t0_ifindex=17; t0_peer=19;
    assert(!mv643xx_eth_poll(&mp.napi,0) && !calls);
    for(unsigned k=0;k<ARRAY_SIZE(rows);k++){
        unsigned n=rows[k][0], stride=rows[k][1];
        unsigned selected=n?1+(n-1)/stride:0;
        unsigned saved=selected<256?selected:256;
        exact=extended=UINT32_MAX-1; last=(u32)exact; wraps=0;
        t0_irqs[0]=UINT32_MAX-2; t0_irqs[1]=UINT32_MAX;
        snprintf(buf,sizeof(buf),"%u",stride);
        assert(!t0_ops.set(buf,NULL));
        assert(t0_ops.get(buf,NULL)==-EBUSY);
        for(unsigned i=0;i<n;i++){
            calls=0; extra=pairs[i%5];
            assert(!mv643xx_eth_poll(&mp.napi,0));
            assert(calls==((i%stride==0 && i/stride<256)?5:0));
            advance(1u<<24);
        }
        assert(!t0_ops.set("0",NULL));
        assert(!t0_pending && !bh);
        assert(wraps==exact>>32);
        assert(t0_banks[0].lost==selected-saved);
        assert(t0_banks[0].used==saved);
        for(t0_port=0;t0_port<2;t0_port++){
            printf("CASE %u %u %u %u\n",n,stride,t0_port,wraps);
            t0_offset=0;
            do {
                int len=t0_ops.get(buf,NULL);
                assert(len>0 && len<PAGE_SIZE && strlen(buf)==(size_t)len);
                fputs(buf,stdout);
                t0_offset+=2;
            }while(t0_offset<t0_banks[t0_port].used);
        }
    }
    /* A full turn between consecutive 32-bit samples cannot be recovered. */
    u64 later=exact+(1ULL<<32);
    fake.reg=~(u32)later;
    assert(clocksource_mmio_readl_down(&cs)==last && exact!=later);
    return 0;
}
