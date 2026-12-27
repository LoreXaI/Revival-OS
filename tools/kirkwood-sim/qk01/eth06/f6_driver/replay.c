// SPDX-License-Identifier: GPL-2.0-only
/* T0 harness idioms. DMA and Linux services are synthetic. */
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#undef __BIG_ENDIAN
#ifndef __LITTLE_ENDIAN
#define __LITTLE_ENDIAN 1
#endif
#define likely(x) (x)
#define CONFIG_MV643XX_ETH_T0 1
#define CONFIG_MV643XX_ETH_F25 1
#define __iomem
#define noinline
#define module_param_named(...)
#define READ_ONCE(x) (x)
#define container_of(p,t,f) ((t *)((char *)(p) - offsetof(t,f)))
typedef uint32_t dma_addr_t, u32;
typedef uint64_t u64;
typedef uint16_t u16;
typedef uint8_t u8;
typedef unsigned spinlock_t;
struct netdev_queue { int locked; };
struct net_device {
	int ifindex;
	struct { int tx_errors; } stats;
	struct netdev_queue q;
};
struct napi_struct { bool denied; };
struct work_struct { int dummy; };
struct timer_list { unsigned due; };
struct sk_buff_head { int queued; };
struct sk_buff { unsigned char bytes[2048], *data, *tail; unsigned len; };
#include "layout.h"

#define RING 128
#define TX_RING 512
#define NET_IP_ALIGN 2
#define NET_SKB_PAD 32
static struct mv643xx_eth_private dev;
static struct net_device net;
static struct rx_desc rx[RING];
static struct tx_desc tx[TX_RING];
static char maps[TX_RING];
static struct sk_buff *ring[RING], skbs[RING], out;
static bool alloc_fault, map_fault, soft, hard, irq_off;
static int releases, recycled, budget_seen, unmaps, freed, alloc, fast, writes, stats;
static unsigned char base[64];
#define NET_START (NET_SKB_PAD + SKB_DMA_REALIGN)
#define in_serving_softirq() soft
#define irqs_disabled() irq_off
#define in_hardirq() hard
#define netdev_alloc_skb(dev, size) fresh(size, false)
#define napi_alloc_skb(napi, size) fresh(size, true)
static struct sk_buff *fresh(int size, bool r1)
{
	assert(size + (r1 ? NET_IP_ALIGN : 0) == 1536 + SKB_DMA_REALIGN);
	fast += r1;
	if (alloc_fault)
		return NULL;
	struct sk_buff *s = &skbs[alloc++ % RING];
	s->len = 0;
	s->data = s->tail = s->bytes + NET_SKB_PAD + (r1 ? NET_IP_ALIGN : 0);
	return s;
}
static void __skb_push(struct sk_buff *s, int n) { s->data -= n; s->len += n; }
static void __skb_trim(struct sk_buff *s, int n) { s->len = n; s->tail = s->data+n; }
static void skb_reserve(struct sk_buff *s, int n) { s->data += n; s->tail += n; }
#define skb_end_pointer(s) ((s)->bytes+sizeof((s)->bytes))
#define dma_map_single(d,ptr,size,dir) map_rx(skb, size)
static dma_addr_t map_rx(struct sk_buff *s, int size)
{
	assert(!s->len && s->data == s->tail && s->data == s->bytes+NET_START);
	assert(size == sizeof(s->bytes)-NET_START);
	return size;
}
#define dma_mapping_error(...) map_fault
#define dev_kfree_skb_any(skb) (++freed)
#define wmb() ((void)0)
#define __netif_tx_lock_bh(nq) assert(!((nq)->locked++))
#define __netif_tx_unlock_bh(nq) assert((nq)->locked-- == 1)
#define netdev_get_tx_queue(net, i) (&(net)->q)
#define TSO_HEADER_SIZE 128
#define dma_unmap_single(...) (++unmaps)
#define dma_unmap_page(...) (++unmaps)
#define WARN_ON(x) (x)
#define netdev_info(...) ((void)0)
static struct sk_buff *__skb_dequeue(struct sk_buff_head *h)
{
	assert(h->queued-- > 0);
	return &out;
}
static void dev_consume_skb_any(struct sk_buff *s) { assert(s == &out); releases++; }
static void napi_consume_skb(struct sk_buff *s, int n)
{
	assert(s == &out && n > 0);
	recycled++;
	budget_seen = n;
}

#define min(a,b) ((a)<(b)?(a):(b))
#define likely(x) (x)
#define unlikely(x) (x)
#define BUG() assert(0)
#define HZ 100
#define jiffies 10
#define mod_timer(t,x) ((t)->due=(x))
#define del_timer(t) ((t)->due=0)
#define handle_link_event(mp) assert(0)
#define fls(x) (32 - __builtin_clz(x))
#define mv643xx_eth_collect_events(...) 0
#define txq_kick(...) assert(0)
#define txq_maybe_wake(...) ((void)0)
#define rxq_process(...) (assert(0),0)
#define INT_MASK 4
#define writel(v,a) do { assert((a)==base_mem+INT_MASK && (v)==7); writes++; } while(0)
static unsigned char *base_mem = base;
static u64 ticks;
#define ktime_get_ns() (++ticks)
#define napi_complete_done(n, w) (!(n)->denied)
#include "data.h"

static void reset(unsigned mode)
{
	dev = (struct mv643xx_eth_private){ .dev=&net, .f6_mode=mode, .base=base,
		.int_mask=7, .skb_size=1536+SKB_DMA_REALIGN };
	net = (struct net_device){ .ifindex=17 };
	dev.rxq[0] = (struct rx_queue){ .rx_ring_size=RING, .rx_desc_area=rx, .rx_skb=ring };
	dev.txq[0] = (struct tx_queue){ .tx_ring_size=TX_RING, .tx_desc_area=tx,
		.tx_desc_mapping=maps, .tso_hdrs_dma=0x100000 };
	alloc_fault = map_fault = hard = irq_off = false;
	soft = true;
	alloc = fast = releases = recycled = budget_seen = unmaps = freed = writes = 0;
	memset(t0_banks, 0, sizeof(t0_banks));
	t0_banks[1].target = 17;
	t0_stride = stats;
}

static int poll(int budget)
{
	struct t0_sample s = {0};
	int n = t0_poll_body(&dev.napi, budget, t0_match(&net), stats ? &s : NULL);
	bool complete = n < budget;
	bool issue = complete && (!dev.napi.denied || !(dev.f6_mode & F6_ARM));
	assert(!!s.write == (stats && issue));
	assert(!!s.result == (stats && complete));
	return n;
}

static void check(unsigned mode)
{
	reset(mode);
	struct rx_queue *r = dev.rxq;
	struct tx_queue *t = dev.txq;
	struct t0_bank *b = &t0_banks[1];
	bool r1 = !!(mode & F6_RX), txfast = !!(mode & F6_TX);
	assert(rxq_refill(r, RING, false) == RING && !fast);
	/* Two whole refill rotations, starting with the opening SKBs. */
	for (int i=0; i<4; i++) {
		r->rx_desc_count -= 64;
		dev.work_rx_refill = 1;
		assert(poll(64) == 64 && r->rx_desc_count == RING);
		assert(!poll(64));
	}
	for (int i=0; i<RING; i++) {
		struct sk_buff *s = ring[i];
		assert(s->tail == s->data && s->data == s->bytes + NET_START + 2 && !s->len);
		assert(rx[i].buf_size == sizeof(s->bytes)-NET_START);
	}
	assert(fast == r1*256 && b->f6.r1_ok == stats*fast);
	r->rx_desc_count--;
	alloc_fault = true;
	dev.work_rx_refill = 1;
	assert(!poll(64) && dev.oom && dev.rx_oom.due == 20);
	assert(!poll(0) && dev.oom && dev.rx_oom.due == 20);
	alloc_fault = false;
	map_fault = true;
	assert(!poll(64) && dev.oom && freed == 1 && r->rx_desc_count == RING-1);
	map_fault = false;
	assert(!poll(64) && !dev.oom && !dev.rx_oom.due && r->rx_desc_count == RING);
	assert(b->f6.r1_calls == stats*r1*259 && b->f6.r1_ok == stats*r1*257);
	int prior = writes;
	dev.napi.denied = true;
	assert(!poll(64) && writes == prior + !(mode & F6_ARM));
	assert(b->f6.suppressed == (stats && (mode & F6_ARM)));
	dev.napi.denied = false;
	assert(!poll(64) && writes == prior + !(mode & F6_ARM) + 1);

	for (int i=0; i<TX_RING; i++) {
		tx[i] = (struct tx_desc){.cmd_sts=TX_ENABLE_INTERRUPT};
		maps[i] = i%2;
	}
	t->tx_desc_count = t->tx_skb.queued = TX_RING;
	dev.work_tx = 1;
	for (int i=0; i<8; i++)
		assert(poll(41) == 41);
	assert(!poll(41) && !t->tx_desc_count && releases + recycled == TX_RING);
	assert(recycled == txfast*TX_RING && budget_seen == txfast*41 && unmaps == TX_RING);
	assert(b->f6.tx_calls == stats*recycled);
	int old = recycled;
	tx[0].cmd_sts = ERROR_SUMMARY;
	t->tx_desc_count = 2;
	t->tx_skb.queued = 1;
	assert(txq_reclaim(t, 1, 0, 64) == 1 && t->f6_tx_error);
	assert(txq_reclaim(t, 1, 0, 64) == 1 && !t->f6_tx_error);
	assert(net.stats.tx_errors == 1 && recycled == old);
	for (int fault=0; fault<6; fault++) {
		soft = fault != 0; hard = fault == 1; irq_off = fault == 2;
		t->tx_desc_count = t->tx_skb.queued = 1;
		tx[t->tx_used_desc].cmd_sts = TX_ENABLE_INTERRUPT | (fault==5 ? ERROR_SUMMARY : 0);
		assert(txq_reclaim(t, 1, fault==3, fault==4 ? 0 : 64) == 1 && recycled == old);
		if (fault < 3) {
			r->rx_desc_count--;
			assert(rxq_refill(r,1,true)==1 && fast == r1*259);
		}
	}
	assert(!net.q.locked && !t->tx_skb.queued && !t->tx_desc_count);
}
int main(void)
{
	for (stats=0; stats<=1; stats++)
		for (unsigned mode=0; mode<8; mode++)
			check(mode);
	puts("8 modes x OFF/ON PASS");
}
