// SPDX-License-Identifier: GPL-2.0-or-later
/* Host-only ownership monitors. Deliberately no Linux allocator emulation. */
typedef unsigned char u8;
#define PAGE_SIZE 4096
#define SMP_CACHE_BYTES 32
#define SKB_WITH_OVERHEAD(n) ((n)-256)
#define NET_IP_ALIGN 2
#define NET_SKB_PAD 32
#define SKB_DMA_REALIGN 0
#define ETH_HLEN 14
#define ALIGN(n,a) (((n)+(a)-1)&~((a)-1))
#define IS_ERR(ptr) ((ptr)==NULL)
#define BUILD_BUG_ON(x) _Static_assert(!(x),"configuration")
#define DMA_FROM_DEVICE 1
#define NUMA_NO_NODE (-1)
#define PP_FLAG_DMA_MAP 1
#define PP_FLAG_DMA_SYNC_DEV 2
#define BUFFER_OWNED_BY_DMA 0x80000000u
#define RX_ENABLE_INTERRUPT 0x20000000u
#define RX_FIRST_DESC 0x08000000
#define RX_LAST_DESC 0x04000000
#define LAYER_4_CHECKSUM_OK 0x40000000
#define ERROR_SUMMARY 1
#define CHECKSUM_UNNECESSARY 1
#define unlikely(x) (x)
#define likely(x) (x)
#define fls(x) (32-__builtin_clz(x))
#define min(x,y) ((x)<(y)?(x):(y))
#define BUG() abort()
#define wmb() ((void)0)
#define rmb() ((void)0)
#define netdev_err(...) ((void)0)
#define netdev_warn(...) ((void)0)
#define net_ratelimit() false
#define kcalloc(n,size,gfp) calloc(n,size)
#define kfree(ptr) free(ptr)
#define ioremap(...) NULL
#define iounmap(ptr) abort()
#define dma_alloc_coherent(dev,size,dma,gfp) (*(dma) = 0,calloc(1,size))
#define dma_free_coherent(dev,size,ptr,dma) free(ptr)
#define container_of(napi,type,member) g
#define mod_timer(t,time) ((t)->pending=true)
#define del_timer(t) ((t)->pending=false)
#define add_timer(t) do { assert(!(t)->pending); (t)->pending=true; } while (0)
#define del_timer_sync del_timer
#define jiffies 10
#define HZ 100
#define netdev_priv(dev) g
#define request_irq(...) 0
#define free_irq(...) ((void)0)
#define napi_enable(n) do { assert(!(n)->enabled); (n)->enabled=true; } while (0)
#define napi_disable(n) do { assert((n)->enabled); (n)->enabled=false; } while (0)
#define INT_EXT 1
#define INT_RX_0 2
#define INT_TX_END_0 4
#define INT_EXT_LINK_PHY 1
#define INT_EXT_TX 2
#define TX_IN_PROGRESS 8
#define TX_FIFO_EMPTY 16
#define SERIAL_PORT_ENABLE 1
#define DO_NOT_FORCE_LINK_FAIL 2
#define FORCE_LINK_PASS 4
#define txq_init(mp,i) (fail_tx ? -ENOMEM : 0)
#define txq_deinit(...) ((void)0)
#define txq_disable(...) ((void)0)
#define tx_set_rate(...) ((void)0)
#define txq_reset_hw_ptr(q) ((void)(q))
#define txq_set_rate(...) ((void)0)
#define txq_set_fixed_prio_mode(...) ((void)0)
#define rxq_enable(q) do { assert((q)->rx_desc_area); starts++; } while (0)
#define netif_running(dev) true
#define netif_carrier_off(...) ((void)0)
#define netif_tx_stop_all_queues(...) ((void)0)
#define netif_tx_wake_all_queues(...) ((void)0)
#define phy_stop(...) abort()
#define phy_start(...) abort()
#define phy_init_hw(...) abort()
#define mv643xx_eth_get_link_ksettings(dev,p) ((void)(p))
#define mv643xx_eth_set_link_ksettings(...) abort()
#define mv643xx_eth_set_features(...) ((void)0)
#define mv643xx_eth_program_unicast_filter(...) ((void)0)
#define mv643xx_eth_get_stats(...) ((void)0)
#define mib_counters_update(...) ((void)0)
#define WRITE_ONCE(x,v) ((x)=(v))
#define udelay(...) abort()
#define txq_kick(...) abort()
#define txq_maybe_wake(...) abort()
#define txq_reclaim(...) (abort(),0)
#define handle_link_event(...) abort()
#define wrlp(mp,reg,val) do { assert(!hard); (void)(val); } while (0)
#define rdlp(mp,reg) read_reg()
static u32 read_reg(void) { return TX_FIFO_EMPTY; }
#define napi_complete_done(n,done) assert(!hard)
#define mv643xx_eth_collect_events(mp) false
#define rxq_disable(q) ((void)0)
struct device { struct device *parent; };
struct net_device_stats { unsigned rx_dropped,rx_bytes,rx_packets,rx_errors; };
struct net_device { struct device dev; struct net_device_stats stats; int mtu,phydev; };
struct napi_struct { bool enabled; };
struct ethtool_link_ksettings { int id; };
struct timer_list { int expires; bool pending; };
struct work_struct { int id; };
struct tx_queue { int id; };
struct mv643xx_eth_private {
	struct net_device *dev;
	struct napi_struct napi;
	unsigned work_rx,work_tx,work_tx_end,work_link,work_rx_refill;
	dma_addr_t rx_desc_sram_addr;
	int rx_ring_size,rx_desc_sram_size,skb_size,oom;
	int int_mask,rxq_count,txq_count;
	struct timer_list rx_oom,mib_counters_timer;
	struct tx_queue txq[1];
	struct rx_queue rxq[1];
};
static struct mv643xx_eth_private *g;
#define rxq_to_mp(q) g
static unsigned maps,unmaps,cpu_sync,dev_sync,active_maps,napi_allocations;
static int ordinary,pages_out,pools,direct,fail_alloc;
static bool soft,hard,hold,fail_map,fail_metadata,fail_copy,pool_fail;
static bool fail_tx;
static unsigned starts;
#define in_serving_softirq() soft
#define in_hardirq() hard
#define irqs_disabled() hard
struct page_pool;
static struct { void *base; unsigned size; struct page_pool *pool; } records[256];

static bool mapped(void *ptr)
{
	for (int i=0;i<256;i++)
		if (records[i].base == ptr) return true;
	return false;
}

static dma_addr_t dma_map_single(struct device *d, void *ptr,unsigned size,int dir)
{
	assert(!mapped(ptr) && dir == DMA_FROM_DEVICE && !hard);
	assert(((uintptr_t)ptr%32)==0 && !(size%8));
	if (fail_map) { fail_map = false; return 0; }
	for (int i=0;i<256;i++) {
		if (!records[i].base) {
			records[i].base=ptr;
			records[i].size=size;
			maps++;
			active_maps++;
			return (uintptr_t)ptr;
		}
	}
	abort();
}

static void dma_unmap_single(struct device *d,dma_addr_t ptr,unsigned size,int dir)
{
	assert(!hard && dir==DMA_FROM_DEVICE && ptr);
	for (int i=0;i<256;i++) {
		if ((uintptr_t)records[i].base==ptr) {
			assert(records[i].size==size);
			records[i].base=NULL;
			records[i].pool=NULL;
			unmaps++;
			active_maps--;
			return;
		}
	}
	abort();
}

#define dma_mapping_error(dev,dma) (!(dma))
#define dma_map_page(dev,page,offset,size,dir) dma_map_single(dev,(page)->data+offset,size,dir)
#define dma_unmap_page dma_unmap_single
struct page_pool_params {
	int order,pool_size,nid,queue_idx,dma_dir,offset,max_len,flags;
	struct device *dev;
	struct net_device *netdev;
};
struct page_pool { struct page_pool_params p; int refs; bool retired; };
struct page {
	unsigned char data[4096];
	struct page_pool *pool;
	bool acquired;
};
static struct page_pool *page_pool_create(const struct page_pool_params *params)
{
	if (pool_fail) return NULL;
	assert(!params->order && params->offset==32 && params->max_len==ALIGN(g->skb_size,32));
	struct page_pool *pool=calloc(1,sizeof(*pool));
	pool->p=*params;
	pool->refs=1;
	pools++;
	return pool;
}

static void pool_put(struct page_pool *pool)
{
	assert(pool->refs>0);
	if (!--pool->refs) {
		assert(pool->retired);
		free(pool);
		pools--;
	}
}

static void page_pool_destroy(struct page_pool *pool)
{
	if (pool) {
		assert(!pool->retired);
		pool->retired=true;
		/* page_pool_scrub drops mappings even for outstanding SKBs. */
		for (int i=0;i<256;i++)
			if (records[i].pool == pool)
				dma_unmap_page(NULL,(uintptr_t)records[i].base,pool->p.max_len,1);
		pool_put(pool);
	}
}

static struct page *page_pool_dev_alloc_pages(struct page_pool *pool)
{
	assert(!hard && !pool->retired);
	if (fail_alloc && !--fail_alloc) return NULL;
	struct page *page=aligned_alloc(32,ALIGN(sizeof(*page),32));
	page->pool=pool;
	page->acquired=false;
	if (pool->p.flags & PP_FLAG_DMA_MAP) {
		if (!dma_map_page(NULL,page,32,pool->p.max_len,1)) { free(page);return NULL; }
		for (int i=0;i<256;i++)
			if (records[i].base == page->data+32) records[i].pool = pool;
		dev_sync++;
	}
	pool->refs++;
	pages_out++;
	return page;
}
#define page_pool_get_dma_addr(page) ((uintptr_t)(page)->data)
#define page_address(page) ((void *)(page)->data)

static void page_pool_dma_sync_for_cpu(struct page_pool *pool,struct page *page,int off,int len)
{
	assert(pool==page->pool && off==0 && len==pool->p.max_len);
	assert(!page->acquired && mapped(page->data+32));
	page->acquired=true;
	cpu_sync++;
}

static void page_pool_put_full_page(struct page_pool *pool,struct page *page,bool local)
{
	assert(!hard && page->pool==pool);
	if (local) { assert(soft && !pool->retired);direct++; }
	if ((pool->p.flags & PP_FLAG_DMA_MAP) && !pool->retired) {
		assert(page->acquired);
		dev_sync++;
		dma_unmap_page(NULL,(uintptr_t)page->data+32,pool->p.max_len,1);
	}
	assert(!mapped(page->data+32));
	free(page);
	pages_out--;
	pool_put(pool);
}

struct sk_buff {
	struct net_device *dev;
	unsigned char *head,*data,*end;
	unsigned len,refs,protocol,ip_summed;
	struct page *page;
	bool marked;
};
static struct sk_buff *held;
static unsigned delivered,checksum;

static struct sk_buff *make_skb(int size,int pad)
{
	if (size>=1000 && fail_alloc && !--fail_alloc) return NULL;
	if (size<1000 && fail_copy) { fail_copy=false;return NULL; }
	struct sk_buff *s=calloc(1,sizeof(*s));
	s->head=aligned_alloc(32,ALIGN(size+pad,32));
	s->data=s->head+pad;
	s->end=s->head+ALIGN(size+pad,32);
	s->dev=g->dev;
	s->refs=1;
	ordinary++;
	return s;
}
#define netdev_alloc_skb(dev,size) make_skb(size,32)
#define netdev_alloc_skb_ip_align(dev,size) make_skb(size,34)
#define napi_alloc_skb(n,size) (assert(soft && !hard),napi_allocations++,make_skb(size,34))
#define skb_end_pointer(skb) ((skb)->end)
#define skb_reserve(skb,size) ((skb)->data += (size))
#define skb_mark_for_recycle(skb) ((skb)->marked=true)
#define eth_type_trans(skb,dev) 1
static struct sk_buff *build_skb(void *addr,int size)
{
	struct page *p=addr;
	assert(size==4096 && (p->pool->p.flags ? p->acquired : !mapped(p->data+32)));
	if (fail_metadata) { fail_metadata=false;return NULL; }
	struct sk_buff *s=calloc(1,sizeof(*s));
	s->head=s->data=addr;
	s->end=s->head+3840;
	s->refs=1;
	s->page=p;
	return s;
}
#define napi_build_skb(addr,size) (assert(soft && !hard),build_skb(addr,size))
static void skb_put(struct sk_buff *s,unsigned size)
{
	assert(s->data+size<=s->end);
	s->len=size;
}
static void release(struct sk_buff *s)
{
	assert(s && s->refs);
	if (--s->refs) return;
	if (s->page) {
		assert(s->marked);
		page_pool_put_full_page(s->page->pool,s->page,false);
	} else {
		assert(!mapped(s->head+32));
		free(s->head);
		ordinary--;
	}
	free(s);
}
#define dev_consume_skb_any release
#define dev_kfree_skb release
#define dev_kfree_skb_any release
static void check_payload(struct sk_buff *s)
{
	assert(s->ip_summed==1 && s->protocol && s->dev==g->dev);
	assert(s->data-s->head==34);
	for (unsigned j=0;j<s->len;j++) assert(s->data[j]==(unsigned char)(j+s->len));
}
static void napi_gro_receive(struct napi_struct *n,struct sk_buff *s)
{
	check_payload(s);
	delivered++;
	checksum=checksum*31+s->len;
	if (hold) { assert(!held);held=s;s->refs++; }
	release(s);
}
#ifdef R0
#define rx_buf rx_skb
#endif
static void verify_ring(void)
{
	struct rx_queue *q=g->rxq;
	int actual=0;
	for (int i=0;i<128;i++) {
		if (q->rx_buf[i]) {
			struct rx_desc *d=q->rx_desc_area+i;
			assert(mapped((void *)d->buf_ptr));
			actual++;
		}
	}
	assert(q->rx_desc_count==actual);
}
