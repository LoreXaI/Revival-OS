/* Compile with extracted driver functions in refill.inc. */
#include <assert.h>
#include <limits.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#ifndef RECOVER
#define RECOVER 0
#endif
typedef unsigned char u8;
typedef unsigned int dma_addr_t;
#define min(a,b) ((a)<(b)?(a):(b))
#define __ffs __builtin_ctz
#define BIT(i) (1U<<(i))
#define SKB_DMA_REALIGN 0
#define DMA_FROM_DEVICE 2
#define BUFFER_OWNED_BY_DMA BIT(31)
#define RX_ENABLE_INTERRUPT BIT(9)
#define HZ 100
#define jiffies 10
#define wmb()
#define MAX_RING 129
#define MAX_SKBS 1100
struct sk_buff {unsigned char *data, area[32]; int active, mapped;} skbs[MAX_SKBS];
struct rx_desc { unsigned buf_ptr,buf_size,cmd_sts; };
struct rx_queue {
 int rx_ring_size,rx_desc_count,rx_used_desc,rx_curr_desc,index,rx_desc_area_size;
 struct sk_buff *rx_skb[MAX_RING];
 struct rx_desc rx_desc_area[MAX_RING];
};
struct timer_list {int expiry;};
struct net_device {struct {void *parent;} dev; void *phydev;};
struct napi_struct { int completions; };
struct mv643xx_eth_private {
 struct napi_struct napi; u8 work_tx,work_tx_end,work_link,work_rx,next_rxq; int *txq; bool port_up;
 u8 work_rx_refill, refill_next, next_refill;
 struct rx_queue rxq[8]; int skb_size,rx_desc_sram_size;
 struct net_device *dev; struct timer_list rx_oom, mib_counters_timer;
 u8 refill_deferred; int rxq_count, txq_count, int_mask;
} priv;
static struct mv643xx_eth_private *rxq_to_mp(struct rx_queue *q) {
 assert(&priv.rxq[q->index]==q); return &priv;
}
static int allocs, maps, unmaps, freed, fail_alloc, fail_map, failed, map_failed;
static bool reject_all;
static struct sk_buff *netdev_alloc_skb(struct net_device *dev,int size){
 assert(dev==priv.dev && size==32);
 if(++allocs==fail_alloc || reject_all){failed++;return NULL;}
 for(int i=1;i<MAX_SKBS;i++) if(!skbs[i].active){
  struct sk_buff *s=&skbs[i]; s->active=1; s->data=s->area; return s;
 }
 abort();
}
static unsigned char *skb_end_pointer(struct sk_buff *s){return s->area+sizeof(s->area);}
static void skb_reserve(struct sk_buff *s,int n){s->data+=n;}
static dma_addr_t dma_map_single(void *parent,unsigned char *data,int size,int type){
 assert(!parent && size==32 && type==DMA_FROM_DEVICE);
 if(++maps==fail_map){map_failed++;return 0;}
 for(unsigned i=1;i<MAX_SKBS;i++) if(skbs[i].area==data) {
  assert(skbs[i].active && !skbs[i].mapped);skbs[i].mapped=1;return i;
 }
 abort();
}
static int dma_mapping_error(void *parent,dma_addr_t addr){assert(!parent);return !addr;}
static void dev_kfree_skb(struct sk_buff *s){assert(!s->mapped && s->active);s->active=0;freed++;}
static void mod_timer(struct timer_list *t,int when){assert(!t->expiry && when==20);t->expiry=when;}
static int timer_pending(struct timer_list *t){return !!t->expiry;}
static int tx_calls,tx_zero,rx_seen,rx_ready;
static bool expire_during_rx;
static inline void oom_timer_wrapper(struct timer_list *t);
static void consume(struct rx_queue *q,int n);
static int rxq_process(struct rx_queue *q,int limit) {
 int done=min(min(limit,q->rx_desc_count),rx_ready);rx_ready-=done;consume(q,done);rx_seen+=done;
 if(expire_during_rx){
  assert(priv.rx_oom.expiry);
  priv.rx_oom.expiry=0;
  oom_timer_wrapper(&priv.rx_oom);
  expire_during_rx=false;
 }
 if(done<limit)priv.work_rx &= ~BIT(q->index);
 return done;
}
#define unlikely(x) (x)
#define container_of(p,t,m) (assert((p)==&priv.m), &priv)
#define mv643xx_eth_collect_events(mp)
#define handle_link_event(mp) abort()
#define txq_kick(q) abort()
#define rcu_read_lock()
#define rcu_read_unlock()
#define spin_lock_irqsave(l,f) ((f)=0)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define napi_is_scheduled(n) false
#define wrlp(mp,m,v) ((void)0)
#define rxq_disable(q) ((void)0)
#define iounmap(area) ((void)0)
#define dma_free_coherent(dev,sz,area,addr) ((void)0)
#define kfree(array) ((void)0)
#define netdev_err(...) abort()
#define dev_consume_skb_any dev_kfree_skb
static void dma_unmap_single(void *parent,unsigned id,int size,int type){
 assert(!parent && size==32 && type==DMA_FROM_DEVICE && skbs[id].mapped);
 skbs[id].mapped=0;unmaps++;
}
#ifdef SAMPLE
struct mv643xx_poll_sample {int tx_desc,link,tx_kick,rx_desc,refill_calls,refill_ok,refill_fail;};
static int starts,finishes,at_start,failures_start;
static void poll_start(struct mv643xx_eth_private *mp,struct mv643xx_poll_sample *s,int budget){
 assert(mp==&priv && s && budget>=0);starts++;at_start=allocs;failures_start=failed+map_failed;
}
static void poll_finish(struct mv643xx_eth_private *mp,struct mv643xx_poll_sample *s,int budget,int returned){
 assert(mp==&priv && s->rx_desc==rx_seen && s->refill_fail==failed+map_failed-failures_start);
 assert(s->refill_ok+s->refill_fail==allocs-at_start && !!s->refill_calls==!!(allocs-at_start));
 assert(returned==budget || returned==rx_seen);
 finishes++;
}
#endif
static int mv643xx_eth_tx_poll(struct mv643xx_eth_private *mp,bool tx_only) {
 assert(mp==&priv);tx_calls++;tx_zero+=tx_only;return 0;
}
static bool napi_complete_done(struct napi_struct *n,int done) {
 assert(done==rx_seen);n->completions++;return true;
}
/* Exercise the driver's actual open, stop and timer functions. The stop
 * stub interleaves a callback after port_up clears, before timer sync.
 */
static int scheduled, cancelled, disabled, synced;
#define netdev_priv(dev) (assert((dev)==priv.dev), &priv)
#define from_timer(mp,t,m) (assert((t)==&priv.m), &priv)
#define spin_lock_irq(l) ((void)0)
#define spin_unlock_irq(l) ((void)0)
#define mv643xx_eth_schedule(mp) (scheduled++)
#define rdlp(mp,reg) ((void)0)
#define request_irq(...) 0
#define free_irq(...) ((void)0)
#define mv643xx_eth_recalc_skb_size(mp) ((void)0)
#define port_start(mp) ((void)0)
#define port_reset(mp) assert(disabled && synced && !priv.rx_oom.expiry)
#define txq_init(mp,i) 0
#define txq_deinit(q) ((void)0)
#define add_timer(t) ((void)0)
#define napi_enable(n) (disabled=synced=0)
#define synchronize_net() (synced=1)
#define netif_carrier_off(dev) ((void)0)
#define phy_stop(phydev) abort()
#define mv643xx_eth_get_stats(dev) ((void)0)
#define mib_counters_update(mp) ((void)0)
#define INT_EXT 1
#define INT_RX_0 4
#define INT_TX_END_0 (1<<19)
static int rxq_init(struct mv643xx_eth_private *mp,int i){
 struct rx_queue *q=&mp->rxq[i];
 int size=q->rx_ring_size;
 memset(q,0,sizeof(*q));q->index=i;q->rx_ring_size=size;
 return 0;
}
static void napi_disable(struct napi_struct *n){
 assert(n==&priv.napi && !priv.port_up && !disabled);
 if(priv.rx_oom.expiry){
  int before=scheduled;
  oom_timer_wrapper(&priv.rx_oom);
  assert(scheduled==before);
 }
 disabled=1;
}
static void del_timer_sync(struct timer_list *t){
 assert(disabled && synced);
 if(t==&priv.rx_oom && t->expiry)cancelled++;
 t->expiry=0;
}
#include "refill.inc"
static void init(int qs,int size) {
 static struct net_device netdev;
 memset(&priv,0,sizeof(priv)); priv.dev=&netdev; priv.skb_size=32;
 for(int i=0;i<qs;i++){
  struct rx_queue *q=&priv.rxq[i];q->index=i;q->rx_ring_size=size;
  priv.work_rx_refill|=BIT(i);
 }
 fail_alloc=fail_map=allocs=maps=freed=unmaps=failed=map_failed=0;
 priv.rxq_count=qs; reject_all=false;rx_ready=0;
}
static void consume(struct rx_queue *q,int n){
 assert(n>=0 && n<=q->rx_desc_count);
 while(n--){
  int i=q->rx_curr_desc;
  struct rx_desc *d=&q->rx_desc_area[i];
  struct sk_buff *s=q->rx_skb[i];
  assert(s && s==&skbs[d->buf_ptr] && s->mapped && s->data==s->area+2);
  assert(d->buf_size==32 && d->cmd_sts==(BUFFER_OWNED_BY_DMA|RX_ENABLE_INTERRUPT));
  s->mapped=0;unmaps++;dev_kfree_skb(s);q->rx_skb[i]=NULL;
  q->rx_desc_count--;q->rx_curr_desc=(i+1)%q->rx_ring_size;
  priv.work_rx_refill|=BIT(q->index);
 }
}
static void step(int budget) {
 int before=allocs;
 u8 eligible=priv.work_rx_refill;
 if(timer_pending(&priv.rx_oom))eligible &= ~priv.refill_deferred;
 int cap=64+(RECOVER && eligible ? 16 : 0);
 int c=priv.napi.completions,t=tx_calls,z=tx_zero;rx_seen=0;
 int ret=mv643xx_eth_poll(&priv.napi,budget);
 assert(tx_calls==t+1 && tx_zero==z+!budget);
#ifdef SAMPLE
 assert(starts==tx_calls && finishes==tx_calls);
#endif
 assert(0<=rx_seen && rx_seen<=budget);
 bool retry=priv.work_rx_refill && !timer_pending(&priv.rx_oom);
 if(RECOVER)retry |= !!(priv.work_rx_refill & ~priv.refill_deferred);
 if(!budget || rx_seen==budget || priv.work_tx || retry){
  assert(ret==budget && priv.napi.completions==c);
 }else assert(ret==rx_seen && priv.napi.completions==c+1);
 assert(allocs-before<=(budget?cap:0));
 for(int i=0;i<8;i++){
  struct rx_queue *q=&priv.rxq[i];
  if(!q->rx_ring_size)continue;
  assert((q->rx_curr_desc+q->rx_desc_count)%q->rx_ring_size==q->rx_used_desc);
  assert(!!(priv.work_rx_refill&BIT(i))==(q->rx_desc_count<q->rx_ring_size));
  for(int j=0;j<q->rx_ring_size;j++)
   assert(!!q->rx_skb[(q->rx_curr_desc+j)%q->rx_ring_size]==(j<q->rx_desc_count));
 }
}
static void drain(void){
 int n=0;
 while(priv.work_rx_refill){assert(++n<=17);step(1);}
 for(int i=0;i<8;i++)if(priv.rxq[i].rx_ring_size)rxq_deinit(&priv.rxq[i]);
 assert(unmaps==maps-map_failed && freed==allocs-failed);
}
static void recovery(void){
 /* With 64 arrivals each turn the original 64 credits cannot pay off debt. */
 init(1,128);
 struct rx_queue *q=priv.rxq;
 assert(rxq_refill(q,INT_MAX)==128);
 consume(q,64);
 printf("RX64 holes");
 for(int i=1;i<=8;i++){
  int before=allocs;
  rx_ready=64;priv.work_rx=1;step(64);
  int debt=RECOVER ? 64-min(i,4)*16 : 64;
  assert(rx_seen==64 && q->rx_desc_count==128-debt);
  assert(allocs-before==(RECOVER && i<=4 ? 80 : 64));
  printf(" %d",128-q->rx_desc_count);
 }
 puts("");
 drain();

 /* A short three-slot turn leaves a final partial turn of 13. The
  * cursor must move past that queue even at budget one with zero RX.
  */
 init(8,128);
 assert(rxq_refill(q,INT_MAX)==128);
 consume(q,3);
 priv.next_rxq=7;
 int last=RECOVER ? 5 : 4;
 step(1);
 assert(!rx_seen && priv.next_rxq==7 && priv.next_refill==last+1);
 assert(q[last].rx_desc_count==13 && !q[last+1].rx_desc_count);
 step(0);
 assert(priv.next_refill==last+1 && !q[last+1].rx_desc_count);
 step(1);
 assert(q[last+1].rx_desc_count==16 && priv.next_rxq==7);
 drain();

 /* Keep seven queues advancing while one allocation or mapping fails. */
 for(int mapping=0;mapping<2;mapping++){
  init(8,128);
  if(mapping)fail_map=16;else fail_alloc=16;
  step(64);step(64);
  assert(timer_pending(&priv.rx_oom) && q->rx_desc_count==15);
  for(int i=1;i<8;i++){
   if(RECOVER)assert(q[i].rx_desc_count>=16);
   else assert(!q[i].rx_desc_count);
  }
  assert(allocs==(RECOVER ? 160 : 16));
  for(int i=0;i<12;i++)step(64);
  assert(priv.work_rx_refill==(RECOVER ? 1 : 255));
  int before=allocs;
  step(0);step(64);
  assert(before==allocs);
  priv.rx_oom.expiry=0;drain();
 }

 /* Even if every queue fails, only one attempt per queue per deadline. */
 init(8,128);reject_all=true;
 for(int i=1;i<=3;i++){
  step(64);
  assert(allocs==i*(RECOVER ? 8 : 1) && timer_pending(&priv.rx_oom));
  step(0);step(64);
  assert(allocs==i*(RECOVER ? 8 : 1) && priv.napi.completions==i*2);
  priv.rx_oom.expiry=0;
 }
 reject_all=false;drain();

 /* Partial open, active timer at stop, reopen without resetting priv. */
 init(2,128);fail_map=10;
 assert(!mv643xx_eth_open(priv.dev));
 assert(priv.port_up && priv.work_rx_refill==1 && timer_pending(&priv.rx_oom));
 consume(q+1,32);step(64);
 assert(q[1].rx_desc_count==(RECOVER ? 128 : 96));
 int before=cancelled;
 assert(!mv643xx_eth_stop(priv.dev));
 assert(cancelled==before+1 && !timer_pending(&priv.rx_oom));
 assert(unmaps==maps-1 && freed==allocs);
 assert(!mv643xx_eth_open(priv.dev));
 assert(!priv.refill_deferred && !priv.work_rx_refill && !timer_pending(&priv.rx_oom));
 consume(q,1);fail_alloc=allocs+1;step(64);
 assert(timer_pending(&priv.rx_oom));
 /* Expiry while a positive-budget poll already owns the queues. */
 before=scheduled;
 int attempts=allocs;
 expire_during_rx=true;rx_ready=1;priv.work_rx=1;step(64);
 assert(scheduled==before+1 && allocs==attempts);
 step(0);assert(priv.work_rx_refill==1);
 step(64);assert(!priv.work_rx_refill);
 assert(!mv643xx_eth_stop(priv.dev));
 assert(unmaps==maps-1 && freed==allocs-1);
 puts("PASS sustained debt, fairness, allocation/map failures, timer, stop and reopen");
}
/* Mix healthy and deferred queues through the shared retry deadline. */
static void mixed_deferred_masks(void)
{
 for (int deferred = 1; deferred < 255; ++deferred) {
  init(8, 128);
  priv.port_up = true;
  int delayed_holes = 0, eligible_holes = 0;
  for (int q = 0; q < 8; ++q) {
   assert(rxq_refill(&priv.rxq[q], INT_MAX) == 128);
   if (deferred & BIT(q)) {
    consume(&priv.rxq[q], q + 5);
    delayed_holes += q + 5;
   }
  }
  reject_all = true;
  step(64);
  assert(priv.refill_deferred == deferred && timer_pending(&priv.rx_oom));
  reject_all = false;
  for (int q = 0; q < 8; ++q) {
   if (!(deferred & BIT(q))) {
    consume(&priv.rxq[q], q + 5);
    eligible_holes += q + 5;
   }
  }
  for (int poll = 0; poll < 12; ++poll) {
   if (poll == 6) {
    priv.rx_oom.expiry = 0;
    oom_timer_wrapper(&priv.rx_oom);
    eligible_holes += delayed_holes;
   }
   rx_ready = 64;
   priv.work_rx = 255 ^ deferred;
   int before = allocs;
   step(64);
   int recovered = min(eligible_holes, 16);
   assert(rx_seen == 64 && allocs - before == 64 + recovered);
   eligible_holes -= recovered;
   int remaining = 0;
   for (int q = 0; q < 8; ++q) {
    int debt = 128 - priv.rxq[q].rx_desc_count;
    if (poll < 6 && (deferred & BIT(q)))
     assert(debt == q + 5);
    else
     remaining += debt;
   }
   assert(remaining == eligible_holes);
   assert(priv.refill_deferred == (poll < 6 ? deferred : 0));
   step(0);
  }
  step(64);
  assert(priv.work_rx_refill == 0);
  drain();
 }
 puts("PASS 254 mixed deferred masks with sustained RX, zero budget and retry expiry");
}
int main(void){
 recovery();
 if (RECOVER)
  mixed_deferred_masks();
 int cases=0;
 for(int n=1;n<=MAX_RING;n++){
  for(int failure=0;failure<2;failure++) for(int bad=1;bad<=n;bad++){
   init(1,n);struct rx_queue *q=priv.rxq;
   priv.work_rx_refill=0;
   if(failure)fail_map=bad;else fail_alloc=bad;
   assert(rxq_refill(q,INT_MAX)==bad-1);
   assert(priv.work_rx_refill==1 && q->rx_used_desc==bad-1 && q->rx_desc_count==bad-1);
   drain();cases++;
   init(1,n);assert(rxq_refill(q,INT_MAX)==n);
   consume(q,n);step(0);assert(allocs==n && priv.work_rx_refill);
   if(failure)fail_map=n+bad;else fail_alloc=n+bad;
   while(!timer_pending(&priv.rx_oom))step(64);
   assert(q->rx_used_desc==bad-1 && q->rx_desc_count==bad-1);
   step(0);step(64);assert(allocs==n+bad && timer_pending(&priv.rx_oom));
   priv.rx_oom.expiry=0;drain();cases++;
  }
  init(1,n);rxq_refill(priv.rxq,INT_MAX);
  rx_ready=n;priv.work_rx=1;step(0);assert(priv.work_rx && allocs==n);
  step(64);assert(rx_seen==min(n,64) && priv.rxq->rx_desc_count==n && !priv.work_rx_refill);
  rx_ready=n;priv.work_rx=1;priv.work_tx=1;fail_alloc=allocs+1;
  step(64);assert(rx_seen==min(n,64) && timer_pending(&priv.rx_oom));
  priv.work_tx=0;step(0);step(64);
  assert(allocs==fail_alloc && timer_pending(&priv.rx_oom));
  priv.rx_oom.expiry=0;drain();cases++;
  init(1,n);fail_map=n;
  assert(rxq_refill(priv.rxq,INT_MAX)==n-1);
  rxq_deinit(priv.rxq);assert(unmaps==maps-1 && freed==allocs);cases++;
  init(8,n);step(64);step(64);
  for(int i=0;i<8;i++)assert(priv.rxq[i].rx_desc_count>=min(16,n));
  for(int j=0;j<32;j++){
   step(64);
   for(int i=0;i<8;i++)consume(&priv.rxq[i],min((i+j)%11,priv.rxq[i].rx_desc_count));
  }
  drain();cases++;
 }
 printf("PASS %d refill cases\n",cases);
}
