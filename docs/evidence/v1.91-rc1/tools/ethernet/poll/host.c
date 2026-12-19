// Userspace harness for selected mv643xx_eth.c functions extracted by host.sh.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include "defs.h"

typedef uint64_t u64;
typedef uint32_t dma_addr_t;
#ifndef REFILL
#define REFILL 0
#endif
#define READ_ONCE(x) (x)
#define smp_load_acquire(x) (*(x))
#define ktime_get_ns() 0
#define max(x,y) ((x)>(y)?(x):(y))
#define timer_pending(t) ((t)->due!=0)
#include "stats.h"
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef enum { IRQ_NONE, IRQ_HANDLED } irqreturn_t;
#define BIT(n) (1u << (n))
#define GENMASK(h,l) (BIT((h)+1)-BIT(l))
#define __ffs(x) __builtin_ctz(x)
#define min(x,y) ((x)<(y)?(x):(y))
#define unlikely(x) (x)
#define SKB_DMA_REALIGN 0
#define CHECKSUM_UNNECESSARY 1
#define WARN_ON(x) (x)
#define HZ 100
#define jiffies 5000

struct sk_buff { int ip_summed, protocol; char *data; };
struct timer_list { int due; };
struct napi_struct { bool scheduled; };
struct netdev_queue { bool stopped; };
struct net_device_stats { int tx_errors, rx_packets, rx_bytes, rx_errors, rx_dropped; };
struct net_device { struct net_device_stats stats; struct netdev_queue q[8]; bool carrier; };
struct rx_desc { u32 cmd_sts, buf_ptr, buf_size, byte_cnt; };
struct tx_desc { u32 cmd_sts, buf_ptr, byte_cnt; };
struct rx_queue {
	int index,rx_desc_count,rx_curr_desc,rx_used_desc,rx_ring_size;
	struct rx_desc rx_desc_area[128];
	struct sk_buff *rx_skb[128];
};
struct tx_queue {
	int index,tx_desc_count,tx_curr_desc,tx_used_desc,tx_ring_size,tx_wake_threshold;
	struct tx_desc tx_desc_area[512];
	char tx_desc_mapping[512];
	u32 tx_desc_dma;
};
struct mv643xx_eth_private {
	struct net_device *dev;
	struct napi_struct napi;
	struct timer_list rx_oom;
	struct tx_queue txq[8];
	struct rx_queue rxq[8];
	int txq_count,rxq_count;
	u8 refill_deferred,next_refill,next_txq,next_rxq,work_tx,work_rx,work_tx_end,work_link,work_rx_refill,oom;
	u32 int_mask;
	bool port_up;
#ifdef CONFIG_MV643XX_ETH_POLL_STATS
	struct mv643xx_poll_stats poll_stats;
	u32 poll_tx_skbs;
	bool poll_rings_live;
#endif
};
static struct mv643xx_eth_private p;
static struct net_device device;
static struct sk_buff skb0;
static u32 reg[1024];
static int alloc_left, consumed, gro, completions, mode, kicks, resets, unmaps;
static bool locked, rcu, map_error;
#define container_of(...) (&p)
#define netdev_priv(dev) ((void)(dev),&p)
#define from_timer(...) (&p)
#define rxq_to_mp(q) (&p)
#define txq_to_mp(q) (&p)
#define netdev_get_tx_queue(dev,i) (&(dev)->q[i])
#define netif_tx_queue_stopped(nq) ((nq)->stopped)
#define netif_tx_wake_queue(nq) ((nq)->stopped=false)
#define netif_carrier_ok(dev) ((dev)->carrier)
#define netif_carrier_off(dev) ((dev)->carrier=false)
#define netif_carrier_on(dev) ((dev)->carrier=true)
#define __netif_tx_lock(q,c) ((void)(q))
#define __netif_tx_unlock(...) ((void)0)
#define __netif_tx_lock_bh(nq) ((void)(nq))
#define __netif_tx_unlock_bh(nq) ((void)(nq))
#define spin_lock_irqsave(l,f) do { assert(!locked); locked=true; (f)=0; } while (0)
#define spin_unlock_irqrestore(l,f) do { assert(locked && !(f)); locked=false; } while (0)
#define rcu_read_lock() (rcu=true)
#define rcu_read_unlock() (rcu=false)
#define rmb() ((void)0)
#define wmb() ((void)0)
#define netdev_err(...) ((void)0)
#define netdev_info(...) ((void)0)
#define net_ratelimit() 0
#define eth_type_trans(...) 0
#define skb_put(...) ((void)0)
#define skb_reserve(...) ((void)0)
#define dev_kfree_skb(skb) assert(skb)
#define skb_end_pointer(skb) ((skb)->data+1536)
#define dma_map_single(...) 1
#define dma_mapping_error(...) map_error
#define dma_unmap_single(...) (unmaps++)
#define dma_unmap_page(...) (unmaps++)
#define IS_TSO_HEADER(q,addr) ((addr)==2)
#define __skb_dequeue(ptr) (&skb0)
#define dev_consume_skb_any(skb) (consumed++)
#define napi_gro_receive(napi,skb) (gro++)
#define netdev_alloc_skb(...) ((alloc_left-->0)?&skb0:NULL)
#define txq_reset_hw_ptr(q) (resets++)
#define txq_enable(q) (kicks++)
#define mod_timer(t,x) ((t)->due=(x))
#define del_timer(t) ((t)->due=0)
#define napi_is_scheduled(n) ((n)->scheduled)
#define napi_schedule(n) ((n)->scheduled=true)
#define rdlp(mp,addr) reg[addr]
#define wrlp(mp,addr,val) wr(addr,val)
static void wr(int addr, u32 v)
{
	if (addr==INT_MASK) {
		assert(locked);
		reg[addr]=v;
	} else {
		reg[addr]&=v;
		if (addr==INT_CAUSE_EXT && !reg[addr]) reg[INT_CAUSE]&=~INT_EXT;
	}
}
static bool napi_complete_done(struct napi_struct *n, int work)
{
	assert(rcu && !locked);
	completions++;
	if (mode==1) return false;
	n->scheduled=false;
	if (mode==2) n->scheduled=true;             // timer wins before rearm
	if (mode==3) p.port_up=false;               // stop wins before rearm
	if (mode==4) reg[INT_CAUSE]|=INT_RX_0;     // cause while masked
	return true;
}
#include "tested.h"

static void init(int queues,int tx,int rx)
{
	static char data[1536];
	memset(&p,0,sizeof p); memset(&device,0,sizeof device); memset(reg,0,sizeof reg);
	skb0.data=data;
	map_error=false;
#ifdef CONFIG_MV643XX_ETH_POLL_STATS
	p.poll_rings_live=true;
#endif
	alloc_left=4096; consumed=gro=completions=mode=kicks=resets=unmaps=0;
	p.dev=&device; p.port_up=true; p.txq_count=p.rxq_count=queues;
	p.int_mask=INT_EXT;
	for (int i=0;i<queues;i++) {
		struct tx_queue *t=&p.txq[i];
		struct rx_queue *r=&p.rxq[i];
		p.int_mask|=(INT_TX_END_0|INT_RX_0)<<i;
		t->index=r->index=i; t->tx_ring_size=512; t->tx_desc_count=tx;
		r->rx_ring_size=r->rx_desc_count=128;
		for (int j=0;j<tx;j++) t->tx_desc_area[j].cmd_sts=TX_ENABLE_INTERRUPT;
		for (int j=0;j<128;j++) {
			r->rx_desc_area[j].cmd_sts=j<rx?(RX_FIRST_DESC|RX_LAST_DESC):BUFFER_OWNED_BY_DMA;
			r->rx_desc_area[j].byte_cnt=64;
			r->rx_skb[j]=&skb0;
		}
		if (tx) { reg[INT_CAUSE]|=INT_EXT; reg[INT_CAUSE_EXT]|=BIT(i); }
		if (rx) reg[INT_CAUSE]|=INT_RX_0<<i;
	}
	reg[INT_MASK]=p.int_mask;
}
static int poll(int b)
{
	int n=mv643xx_eth_poll(&p.napi,b);
	assert(0<=n && n<=b && !locked && !rcu);
#ifdef TRACE
	/* Stream deterministic host state, excluding addresses, after each poll.
	 * Compare only on the same host with the same diagnostic setting.
	 */
	const u32 state[] = {
		b, n, consumed, gro, completions, kicks, resets, unmaps,
		p.work_tx, p.work_tx_end, p.work_link, p.work_rx, p.work_rx_refill,
		p.next_txq, p.next_rxq, p.next_refill, p.rx_oom.due, p.port_up,
		p.napi.scheduled, reg[INT_CAUSE], reg[INT_CAUSE_EXT], reg[INT_MASK]
	};
	assert(fwrite(state, sizeof state, 1, stdout)==1);
	for (int i=0; i<p.rxq_count; i++) {
		const u32 ring[] = {
			p.rxq[i].rx_desc_count, p.rxq[i].rx_curr_desc, p.rxq[i].rx_used_desc,
			p.txq[i].tx_desc_count, p.txq[i].tx_used_desc, device.q[i].stopped
		};
		assert(fwrite(ring, sizeof ring, 1, stdout)==1);
	}
#ifdef CONFIG_MV643XX_ETH_POLL_STATS
	assert(fwrite(&p.poll_stats, sizeof p.poll_stats, 1, stdout)==1);
#endif
#endif
	return n;
}
#define irq() mv643xx_eth_irq(0,&device)
int main(void)
{
	init(1,64,1); assert(irq()==IRQ_HANDLED && !reg[INT_MASK]);
	assert(irq()==IRQ_NONE && !p.work_tx && reg[INT_CAUSE_EXT]);
	assert(poll(64)==64 && consumed==64 && gro==1 && !completions);
	assert(poll(64)==0 && completions==1 && reg[INT_MASK]);
	// A fresh cause must reach RX even while TX work remains queued.
	init(1,200,0); irq();
	assert(poll(64)==64 && p.work_tx && !reg[INT_MASK]);
	reg[INT_CAUSE]|=INT_RX_0;
	p.rxq[0].rx_desc_area[0].cmd_sts=RX_FIRST_DESC|RX_LAST_DESC;
	assert(irq()==IRQ_NONE && poll(64)==64 && gro==1 && consumed==128);
	assert(poll(64)==64 && poll(64)==0 && consumed==200 && completions==1);
	// A backlog of segmented skbs can span calls, only the end consumes one.
	init(1,217,0); irq();
	for (int i=0;i<216;i++) p.txq[0].tx_desc_area[i].cmd_sts=0;
	for (int i=0;i<3;i++) assert(poll(1)==1 && consumed==0 && !completions);
	assert(poll(1)==0 && consumed==1 && unmaps==217 && completions==1);
	// Wake once a stopped queue crosses its threshold.
	init(1,295,0); irq(); device.q[0].stopped=true; p.txq[0].tx_wake_threshold=147;
	for (int i=0;i<2;i++) assert(poll(64)==64 && device.q[0].stopped);
	assert(poll(64)==64 && !device.q[0].stopped);
	// Zero-budget TX scanning must rotate even in the absence of pending bits.
	init(8,128,64); assert(!poll(0) && !poll(0));
	for (int i=0;i<8;i++) assert(p.txq[i].tx_desc_count==112);
	assert(!gro && !completions && !p.work_tx && reg[INT_CAUSE_EXT]==255);
	// Disabled TX queues are ignored, active TX queues cannot need a kick.
	init(1,0,0); reg[INT_CAUSE]=INT_EXT|INT_TX_END_0;
	reg[INT_CAUSE_EXT]=128; reg[TXQ_COMMAND]=1; irq();
	assert(!poll(64) && !p.work_tx && !kicks && !reg[INT_CAUSE_EXT]);
	init(1,12,1); irq(); assert(poll(64)==(REFILL?1:2) && gro==1 && consumed==12);
	init(1,80,1); p.oom=1; p.rx_oom.due=123; p.work_link=1; p.work_tx_end=1;
	assert(poll(0)==0 && consumed==64 && !gro && !completions && p.oom);
	assert(p.rx_oom.due==123 && p.work_link && p.work_tx_end && reg[INT_MASK]);
	assert(reg[INT_CAUSE_EXT] && reg[INT_CAUSE]); irq(); assert(poll(64)==(REFILL?1:2));
	init(1,65,1); irq(); p.txq[0].tx_desc_area[0].cmd_sts|=BUFFER_OWNED_BY_DMA;
	assert(poll(64)==(REFILL?1:2) && gro==1 && !consumed && !p.work_tx && completions==1);
	init(1,70,2); irq(); device.q[0].stopped=true; p.txq[0].tx_wake_threshold=6;
	p.txq[0].tx_desc_area[0].cmd_sts=ERROR_SUMMARY;
	p.txq[0].tx_desc_mapping[1]=DESC_DMA_MAP_PAGE; p.txq[0].tx_desc_area[2].buf_ptr=2;
	p.rxq[0].rx_desc_area[0].cmd_sts|=ERROR_SUMMARY;
	p.rxq[0].rx_desc_area[1].cmd_sts=RX_FIRST_DESC;
	assert(poll(64)==64 && !device.q[0].stopped && consumed==63 && unmaps==65);
	assert(device.stats.rx_dropped==2 && device.stats.rx_errors==1 && !gro && device.stats.tx_errors==1);
	init(1,0,3); irq(); alloc_left=1;
	assert(poll(64)==(REFILL?3:4) && (REFILL || p.oom) && p.work_rx_refill && p.rx_oom.due==5010);
	if (REFILL) {
		assert(!poll(64) && p.rx_oom.due==5010);
		p.rx_oom.due=0;
	}
	oom_timer_wrapper(&p.rx_oom); assert(!reg[INT_MASK]); alloc_left=100;
	assert(poll(64)==(REFILL?0:2) && !p.oom && !p.work_rx_refill && !p.rx_oom.due);
	init(1,0,0); p.rxq[0].rx_desc_count=0; alloc_left=0;
	assert(!rxq_refill(p.rxq,128) && (REFILL || p.oom) && p.work_rx_refill);
	if (REFILL) {
		init(1,65,1); irq(); map_error=true;
		assert(poll(64)==64 && p.rxq[0].rx_desc_count==127 && p.rx_oom.due==5010);
		assert(p.rxq[0].rx_used_desc==0 && !p.rxq[0].rx_skb[0]);
		assert(!poll(64) && p.work_rx_refill && p.rx_oom.due==5010);
		p.rx_oom.due=0; map_error=false; oom_timer_wrapper(&p.rx_oom);
		assert(!poll(64) && !p.work_rx_refill && p.rxq[0].rx_desc_count==128);
	}
	init(1,100,1); device.carrier=true; reg[INT_CAUSE_EXT]|=INT_EXT_LINK_PHY;
	reg[INT_CAUSE]|=INT_TX_END_0; reg[TXQ_CURRENT_DESC_PTR(0)]=1; irq();
	assert(poll(64)==(REFILL?1:2) && consumed==100 && resets==1 && kicks==1 && !device.carrier);
	for (mode=1;mode<=4;) {
		int m=mode; init(1,1,0); mode=m; irq(); assert(poll(64)==0);
		if (m==4) {
			assert(reg[INT_MASK] && irq()==IRQ_HANDLED);
			mode=0; assert(poll(64)==0 && !reg[INT_CAUSE]);
		} else assert(!reg[INT_MASK]);
		mode=m+1;
	}
	init(8,128,64); irq();
	for (int j=0;j<2;j++) assert(poll(64)==64);
	for (int i=0;i<8;i++) assert(p.txq[i].tx_desc_count==112 && p.rxq[i].rx_desc_count==(REFILL?128:112));
	for (int m=1;m<=255;m++) for (int cursor=0;cursor<=8;cursor++) {
		u8 c=cursor; int seen=0;
		while (seen!=m) {
			int q=mv643xx_eth_next_queue(m,&c);
			assert((m&BIT(q)) && !(seen&BIT(q)));
			seen|=BIT(q);
		}
	}
	int cases=0;
	int txv[]={0,1,15,16,17,63,64,65,100,217,512};
	int rxv[]={0,1,15,16,17,31,32,63,64,65,127,128};
	int bv[]={1,2,7,15,16,17,63,64,65};
	for (int q=1;q<=8;q++)
	for (int i=0;i<11;i++) for (int j=0;j<12;j++) for(int k=0;k<9;k++) {
		int tx=txv[i],rx=rxv[j],b=bv[k];
		init(q,tx,rx); irq();
		for (int rounds=0;!completions;rounds++) {
			int oldtx=consumed,oldrx=gro;
			assert(rounds<4096);
			int work=poll(b);
			assert(consumed-oldtx<=64 && gro-oldrx<=b);
			assert((work<b)==!!completions);
		}
		assert(consumed==q*tx && gro==q*rx && !p.work_rx_refill && !p.work_rx && !p.work_tx);
		for (int n=0;n<q;n++) assert(p.rxq[n].rx_desc_count==128 && !p.txq[n].tx_desc_count);
#ifdef CONFIG_MV643XX_ETH_POLL_STATS
		assert(p.poll_stats.tx_skbs==q*tx && p.poll_stats.tx_desc==q*tx);
		assert(p.poll_stats.rx_desc==q*rx && p.poll_stats.rx_gro==q*rx);
		assert(p.poll_stats.refill_ok==q*rx && !p.poll_stats.refill_fail);
		assert(p.poll_stats.complete_calls==1 && p.poll_stats.repoll+1==p.poll_stats.count);
#endif
		cases++;
	}
	printf("PASS. Directed tests, 2295 cursor checks and %d finite workloads.\n",cases);
}
