/* Sequential TX fixture, inherited c1 device/rings and H3 real submit paths.
 * No DMA or network. Synthetic skb with real Linux tso_build_* and tso_start. */
#include "device.h"
#define READ_ONCE(v) (v)
#define likely(x) (x)
#define unlikely(x) (x)
#include "t0-host.h"
#define local_bh_disable() ((void)0)
#define local_bh_enable() ((void)0)
#include "extra.h"
typedef struct { int size, off; char *ptr; } skb_frag_t;
typedef int netdev_tx_t;
static struct { int nr_frags, gso_size, gso_segs; skb_frag_t frags[2]; } sh;
static int fails, calls, released, kicks, linear_fail, linear, stops, warns;
static int pages,singles,freed;
static char hdr[512*256] __attribute__((aligned(8)));
static u32 map(void) { return ++calls == fails ? UINT32_MAX : 0x1000+calls; }
static int flatten(void) { linear++; if (linear_fail) return 1; sh.nr_frags=0; return 0; }
#define DMA_MAPPING_ERROR UINT32_MAX
#define skb_shinfo(skb) (&sh)
#define skb_frag_size(f) ((f)->size)
#define skb_frag_off(f) ((f)->off)
#define skb_frag_address(f) ((f)->ptr)
#define skb_get_queue_mapping(s) 0
#define __skb_linearize(s) flatten()
#define txq_to_mp(q) (&p)
#define netdev_priv(d) (&p)
#define netdev_get_tx_queue(d,i) (&(d)->q[i])
#define netif_tx_stop_queue(q) do { (q)->stopped=1; stops++; } while(0)
#define dma_map_single(...) map()
#define skb_frag_dma_map(...) map()
#define dma_mapping_error(dev,x) ((x)==DMA_MAPPING_ERROR)
#define WARN(...) (++warns)
#define WARN_ON(x) (x)
#define netdev_printk(...) ((void)0)
#define netdev_err(...) ((void)0)
#define netdev_info(...) ((void)0)
#define net_ratelimit() 0
#define netdev_dbg(...) ((void)0)
#define skb_is_gso(s) (sh.gso_size!=0)
#define skb_headlen(s) ((s)->len-(sh.nr_frags?sh.frags[0].size:0))
#define skb_tcp_all_headers(s) 54
#define wmb() ((void)0)
#define __skb_queue_tail(h,s) (++(h)->queued)
#define skb_tx_timestamp(s) ((void)0)
#define dev_kfree_skb_any(s) (++released)
#define txq_enable(q) (++kicks)
#define NETDEV_TX_BUSY 1
#define NETDEV_TX_OK 0
#define MAX_SKB_FRAGS 17
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((a),(b))
#define __netif_tx_lock_bh(n) do {assert(!(n)->locked); (n)->locked=1;} while(0)
#define __netif_tx_unlock_bh(n) do {assert((n)->locked); (n)->locked=0;} while(0)
#define dma_unmap_single(...) (++singles)
#define dma_unmap_page(...) (++pages)
#define dev_consume_skb_any(s) (++freed)
static struct sk_buff mock;
static struct sk_buff *__skb_dequeue(struct sk_buff_head *h) {assert(h->queued==1);h->queued--;return &mock;}
#define skb_transport_offset(s) 34
#define skb_network_offset(s) 14
struct __attribute__((packed)) iphdr {u16 pad,tot_len,id;};
struct __attribute__((packed)) ipv6hdr {u32 pad;u16 payload_len;};
struct __attribute__((packed)) tcphdr {u32 pad,seq;char psh,fin,rst;};
struct __attribute__((packed)) udphdr {u32 pad;u16 len,sum;};
#define htons(v) __builtin_bswap16(v)
#define ntohs(v) __builtin_bswap16(v)
#define ntohl(v) __builtin_bswap32(v)
#define put_unaligned_be32(v,d) do { u32 tmp=__builtin_bswap32(v); memcpy(d,&tmp,4); } while(0)
#define skb_is_gso_tcp(s) 1
#define tcp_hdrlen(s) 20
#define ip_hdr(s) ((struct iphdr *)((s)->data+14))
#define tcp_hdr(s) ((struct tcphdr *)((s)->data+34))
#define ETH_P_IPV6 0x86dd
#define vlan_get_protocol(s) 0
#define EXPORT_SYMBOL(...)
#include "tso.h"
static int skb_tx_csum(struct mv643xx_eth_private *mp, struct sk_buff *skb,
                       u16 *l4i_chk,u32 *command,int length) { return 0; }
#include "submit.h"

static int extra;
static void trial(int test) {
    struct sk_buff s __attribute__((aligned(8))) ={.len=54+1000};
    static struct tx_desc ring[512];
    static char mapping[512];
    memset(ring,0,sizeof(ring)); memset(&sh,0,sizeof(sh));
    memset(&dev,0,sizeof(dev)); memset(&p,0,sizeof(p)); dev.ifindex=2;
    p.dev=&dev;
    struct tx_queue *q=p.txq;
    q->tx_ring_size=512; q->tx_stop_threshold=295; q->tx_curr_desc=q->tx_used_desc=511;
    q->tx_desc_mapping=mapping; q->tx_desc_area=ring; q->tso_hdrs=hdr; q->tso_hdrs_dma=0x1000000;
    calls=fails=warns=kicks=linear=linear_fail=stops=released=pages=singles=freed=0;
    if((test>=1 && test<=3)||test==11) {sh.gso_size=499; sh.gso_segs=3;} /* 499 + 499 + 2 */
    if(test==2 || test==3) fails=test-1;
    if(test>=4 && test<=8) {
        sh.nr_frags=1;
        sh.frags[0]=(skb_frag_t){.size=test<6?4:16,.off=1};
        if(test==5) linear_fail=1;
        if(test>6) fails=test-6;
    }
    if(test==9) q->tx_desc_count=294;
    if(test==10) q->tx_desc_count=511;
    if(test==11) {
        sh.nr_frags=1;
        sh.frags[0]=(skb_frag_t){.size=800,.off=0,.ptr=s.data+254};
    }
    int ret=mv643xx_eth_xmit(&s,&dev);
    if(kicks){
        int n=test==9?1:q->tx_desc_count;
        for(int j=0;j<n;j++)
            assert(!!(ring[(511+j)%512].cmd_sts&TX_ENABLE_INTERRUPT)==(j==n-1));
    }
    if(test!=9 || !extra) printf("%d %d %d %d %d %d %d %d %d %d %d %u %d %lu\n",test,ret,calls,warns,released,kicks,
        linear,stops,q->tx_desc_count,q->tx_curr_desc,q->tx_skb.queued,ring[511].cmd_sts,q->tx_used_desc,q->tx_dropped);
    if(test==1 || test==11) {
        assert(q->tx_desc_count==(test==1?6:7) && calls==(test==1?2:3) && kicks==1 && q->tx_curr_desc==(test==1?5:6));
        for(int i=0;i<3;i++) {
            int idx=i?i*2-1+(test==11):511;
            char *h=hdr+TSO_HEADER_SIZE*idx;
            assert(ntohs(((struct iphdr *)(h+14))->tot_len)==40+(i<2?499:2));
            assert(ntohl(((struct tcphdr *)(h+34))->seq)==(u32)i*499);
            assert(ring[idx].cmd_sts&TX_FIRST_DESC);
        }
    }
    if(test==2 || test==3) assert(q->tx_curr_desc==(test==2?1:3) && !ring[511].cmd_sts && !q->tx_desc_count && !kicks && released==1 && warns==1);
    if(test==4 || test==5) assert(linear==1 && ret==(test==5));
    if(test==7 || test==8) assert(!released && kicks && q->tx_desc_count==2);
    if(test==0||test==1||test==4||test==6||test==11) {
        int n=q->tx_desc_count;
        for(int j=0;j<n;j++) ring[(511+j)%512].cmd_sts&=~BUFFER_OWNED_BY_DMA;
        assert(txq_reclaim(q,16,0)==n && !q->tx_desc_count && freed==1);
        assert(pages==(test==6) && pages+singles==calls);
        printf("reclaim %d %d %d\n",n,pages,singles);
    }
}
int main(void) {
#ifdef CONFIG_MV643XX_ETH_T0
    t0_ifindex=2;
    assert(!t0_ops.set("1",NULL));
#endif
    for(int test=0;test<=11;++test) trial(test);
#ifdef CONFIG_MV643XX_ETH_T0
    assert(!t0_ops.set("0",NULL));
    struct t0_totals *t=&t0_banks[0].total;
    assert(t->xmit==12 && t->busy==1 && t->linear==2 && t->linear_ok==1 && t->drop==3 && t->stops==1);
    assert(t->map_tso==2 && t->map_head==1 && t->map_frag==1);
    assert(t->tso==2 && t->segments==6 && t->small==2 && t->descriptors==22 && t->peak==295);
    assert(t->map_tso_ok==6 && t->map_frag_ok==2 && t->map_head_ok==5);
    assert(t->unmap_page==1 && t->unmap_single==8 && t->coherent_reclaim==8);
    assert(t->ie_head==3 && t->ie_frag==3 && t->ie_tso==2 && t->ie_normal==5);
    assert(!t->ie_missing_skb && !t->ie_forced && !t->reclaim_owned && !t->reclaim_empty);
    assert(t->fill[1]==7 && t->fill[6]==1 && t->drain[0]==5);
    assert(!t0_ops.set("1",NULL));
    extra=1; trial(9);
    struct tx_queue *q=p.txq;
    q->tx_desc_count=1; /* isolate the one owned descriptor, no artificial lead */
    assert(txq_reclaim(q,1,0)==0 && !freed && t->reclaim_owned==1 && t->reclaim_empty==1);
    assert(txq_reclaim(q,1,1)==1 && freed==1 && t->ie_forced==1 && !t->ie_normal && t->forced==1);
    assert(!t0_ops.set("0",NULL));
#endif
}
