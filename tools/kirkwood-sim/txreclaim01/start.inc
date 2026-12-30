/* Synthetic UP fixture. Driver functions are inserted by fixture.py. */
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define min(a,b) ((a)<(b)?(a):(b))
#define IS_ENABLED(x) 0
#define likely(x) (x)
#define unlikely(x) (x)
#define READ_ONCE(x) (x)
#define WARN_ON(x) (x)
#define BUG() assert(0)
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define HZ 100
#define jiffies 10
#define INT_MASK 0x68
#define NETDEV_LINK 0
#define IS_TSO_HEADER(q,p) ((p)==1)
struct napi_struct { int ready; };
struct netdev_queue { int stopped; };
struct sk_buff { int id; };
struct device { struct { int tx_errors; } stats; };
struct tx_queue {
    int index, tx_desc_count, tx_used_desc, tx_curr_desc, tx_wake_threshold;
    int tx_ring_size, tx_skb;
    u32 tx_desc_dma;
    char tx_desc_mapping[512];
    struct tx_desc tx_desc_area[512];
};
struct mv643xx_eth_private {
    struct device *dev;
    struct napi_struct napi;
    int work_tx, work_tx_end, work_rx, work_link, work_rx_refill;
    int txq_count, rxq[1], oom, rx_oom;
    struct tx_queue txq[1];
    u32 int_mask;
    void *base;
};
static struct mv643xx_eth_private port;
static struct device dev;
static struct netdev_queue nq0;
static struct sk_buff buffer;
static unsigned mainreg, extreg, active, ptr, commands, pointers, enable, locks;
static int locked, freed, pages, singles, rx, returned, rearm, refill, allocfail;
#define txq_to_mp(q) (&port)
#define __iomem
#define netdev_get_tx_queue(d,i) ((void)(d),&nq0)
#define __netif_tx_lock_bh(n) do { (void)(n); assert(!locked); locked=1; locks++; } while(0)
#define __netif_tx_unlock_bh(n) do { (void)(n); assert(locked); locked=0; } while(0)
#define __netif_tx_lock(n,cpu) __netif_tx_lock_bh(n)
#define __netif_tx_unlock(n) __netif_tx_unlock_bh(n)
#define netif_tx_queue_stopped(n) ((n)->stopped)
#define netif_tx_wake_queue(n) ((n)->stopped=0)
#define dma_unmap_page(dev,p,l,d) do {assert(locked && (p)==2);pages++;} while(0)
#define dma_unmap_single(dev,p,l,d) do {assert(locked && (p)==3);singles++;} while(0)
#define __skb_dequeue(p) (assert(*(p)>0),--*(p),&buffer)
#define dev_consume_skb_any(skb) do {assert(locked && (skb)==&buffer);freed++;} while(0)
#define netdev_info(d,s) ((void)0)
#define del_timer(t) ((void)0)
#define mod_timer(t,x) ((void)0)
#define fls(x) (32-__builtin_clz(x))
static u32 rdlp(struct mv643xx_eth_private *mp,int reg) {
    assert(mp==&port);
    switch(reg) {
    case INT_CAUSE:return mainreg;
    case INT_CAUSE_EXT:return extreg;
    case TXQ_COMMAND:commands++;return active;
    case TXQ_CURRENT_DESC_PTR(0):assert(locked);pointers++;return ptr;
    default:assert(0);
    }
}
static void wrlp(struct mv643xx_eth_private *mp,int reg,u32 v) {
    assert(mp==&port);
    if(reg==INT_CAUSE) mainreg&=v;
    else if(reg==INT_CAUSE_EXT){extreg&=v;mainreg&=~INT_EXT;}
    else if(reg==TXQ_COMMAND){assert(locked && v==1);active=1;enable++;}
    else assert(0);
}
static int rxq_process(int *q,int max) {
    int n=min(rx,max);
    (void)q;
    assert(!locked);
    rx-=n;refill+=n; returned+=n;
    if(!rx) port.work_rx=0;
    port.work_rx_refill=!!refill;
    return n;
}
static int rxq_refill(int *q,int max){
    int n=min(refill,max);
    (void)q;
    if(allocfail){port.oom=1;return 0;}
    refill-=n;port.work_rx_refill=!!refill;return n;
}
#define handle_link_event(mp) ((void)0)
#define napi_complete_done(n,done) ((n)->ready)
#define writel(v,b) do {assert((v)==port.int_mask);(void)(b);rearm++;} while(0)
