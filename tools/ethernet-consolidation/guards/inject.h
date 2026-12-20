// SPDX-License-Identifier: GPL-2.0-or-later
/* Supplement the pinned host fixture. No access to a rejected DMA address. */
static unsigned leaked, invalid, tx_work, force_count;
static unsigned contexts;
#undef in_serving_softirq
#define in_serving_softirq() (contexts++,soft)
#ifdef ALT_ALIGN
#undef NET_IP_ALIGN
#define NET_IP_ALIGN 0
#endif
static bool carrier, link, blocked_irqs, wake;
static void check_close(struct sk_buff *skb)
{
	/* Count a missing unmap, then repair *only the fixture* before free. */
	unsigned char *base=skb->data-2;
	if (mapped(base)) {
		leaked++;
		dma_unmap_single(NULL,(uintptr_t)base,skb->end-base,DMA_FROM_DEVICE);
	}
	release(skb);
}

static bool intercepted;
static void check_put(struct sk_buff *skb, unsigned len)
{
	/* Halt a bad length at the helper boundary. No out-of-range access. */
	if (len < ETH_HLEN || len > (unsigned)(skb->end-skb->data)) {
		invalid++;
		intercepted=true;
	} else {
		skb_put(skb,len);
	}
}

static void check_receive(struct napi_struct *n, struct sk_buff *skb)
{
	if (intercepted) {
		intercepted=false;
		release(skb);
	} else {
		napi_gro_receive(n,skb);
	}
}

static int reclaim(int limit, int force)
{
	if (force) {
		force_count++;
		return 0;
	}
	assert(limit==16);
	tx_work+=limit;
	return limit;
}

#undef dev_consume_skb_any
#define dev_consume_skb_any check_close
#define skb_put check_put
#define napi_gro_receive check_receive
#undef txq_reclaim
#define txq_reclaim(q,n,f) reclaim(n,f)
#undef txq_maybe_wake
#define txq_maybe_wake(...) ((void)0)
#undef handle_link_event
#undef netif_carrier_off
#define netif_carrier_off(d) (carrier=false)
#define netif_carrier_ok(d) ((void)(d), carrier)
#define netif_carrier_on(d) (carrier=true)
#define netdev_info(d,...) do { if (0) printf(__VA_ARGS__); } while (0)
#define LINK_UP 32
#define PORT_SPEED_MASK 3
#define PORT_SPEED_10 1
#define PORT_SPEED_100 2
#define PORT_SPEED_1000 3
#define FULL_DUPLEX 64
#define FLOW_CONTROL_ENABLED 128
#undef rdlp
static u32 status_reg(void) { return TX_FIFO_EMPTY | (link ? LINK_UP | PORT_SPEED_1000 : 0); }
#define rdlp(mp,reg) status_reg()
#define from_timer(...) g
#define napi_schedule(n) do { assert((n)->enabled); wake=true; } while (0)
#undef irqs_disabled
#define irqs_disabled() (hard || blocked_irqs)
#define timer_container_of(...) g
#define timer_delete del_timer
#define timer_delete_sync del_timer_sync
#define kzalloc_objs(type,n) calloc(n,sizeof(type))
