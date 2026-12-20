/* SPDX-License-Identifier: GPL-2.0-only */
/* Single CPU fixture. No driver, MMIO, timing, cache coherency or IRQ claims. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#ifdef NDEBUG
#error "run with assertions"
#endif
#ifdef CONFIG_ASYNC_TX_DMA
#define ON 1
#else
#define ON 0
#endif
#define __init
#define __exit
#define __async_inline
#define IS_ENABLED(cfg) (cfg || cfg##_MODULE)
#define EXPORT_SYMBOL_GPL(...)
#define module_init(...)
#define module_exit(...)
#define dmaengine_put() ((void)0)
#define printk(...) ((void)0)
#define pr_debug(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define WARN_ONCE(x,...) ((void)(x))
#define BUG() abort()
#define BUG_ON(x) assert(!(x))
#define panic(...) longjmp(trap,1)
#define likely(x) (x)
#define unlikely(x) (x)
#define min(a,b) ((a)<(b)?(a):(b))
#define swap(a,b) do {int t=(a); (a)=(b); (b)=t;} while (0)
#define SZ_128 128
#define SZ_16M (1u<<24)
#define PAGE_SIZE 4096
#define GFP_NOWAIT 0
#define MAX_XOR_BLOCKS 4
#define DMA_COMPLETE 0
#define DMA_ERROR 1
#define XOR_MODE_IN_DESC 1

typedef unsigned char u8;
typedef uintptr_t dma_addr_t;
typedef long long sector_t;
typedef void (*dma_async_tx_callback)(void *);
typedef struct dma_async_tx_descriptor Tx;
typedef struct dma_chan Chan;
struct page { u8 bytes[PAGE_SIZE]; };
struct device { int node; };
struct dma_chan { struct dma_device *device; int table_count, client_count; Chan *following; };
struct dma_device {
    struct dma_device *following;
    unsigned cap_mask;
    int max_xor, copy_align, xor_align, pq_align;
    Chan *channels;
    struct device *dev;
    void (*device_issue_pending)(Chan *);
    Tx *(*device_prep_dma_memcpy)(Chan *, dma_addr_t, dma_addr_t, size_t, unsigned long);
    Tx *(*device_prep_dma_xor)(Chan *, dma_addr_t, dma_addr_t *, unsigned, size_t, unsigned long);
    Tx *(*device_prep_dma_interrupt)(Chan *, unsigned long);
    Tx *(*device_prep_dma_pq)(Chan *, ...);
    Tx *(*device_prep_dma_pq_val)(Chan *, ...);
    Tx *(*device_prep_dma_xor_val)(Chan *, ...);
};
static Tx *unavailable(Chan *ch, ...) { abort(); }
#define dma_maxpq(d,f) 0
#define __2data_recov_4(...) unoffered()
#define __2data_recov_5(...) unoffered()
#define __2data_recov_n(...) unoffered()
#define async_mult(...) unoffered()
static Tx *unoffered(void) { abort(); }
struct dmaengine_unmap_data {
    int refs, to_cnt, from_cnt, bidi_cnt;
    size_t len;
    dma_addr_t addr[24];
};
struct dma_async_tx_descriptor {
    Chan *chan;
    unsigned flags;
    Tx *parent, *next;
    int (*tx_submit)(Tx *);
    dma_async_tx_callback callback;
    void *callback_param;
    struct dmaengine_unmap_data *unmap;
    bool complete, error;
};
struct mv_xor_desc_slot {
    Tx async_tx;
    unsigned type, sources;
    size_t len;
    dma_addr_t dst, src[8];
};
struct mv_xor_chan { Chan channel; int op_in_desc; dma_addr_t dummy_src_addr, dummy_dst_addr; };
struct r5conf { bool skip_copy; };
struct r5dev { struct page *page,*orig_page; int offset,flags,written; };
struct stripe_head {
    struct r5conf *raid_conf;
    struct r5dev dev[4];
    int disks,pd_idx,qd_idx,batch_head,reconstruct_state,count;
    struct { int target; enum sum_check_flags zero_sum_result; } ops;
};
struct bio_vec { int bv_len, bv_offset; struct page *bv_page; };
struct bvec_iter { sector_t bi_sector; int i; };
struct bio { struct bvec_iter bi_iter; struct bio_vec vec; };
#define RAID5_STRIPE_SIZE(c) PAGE_SIZE
#define bio_for_each_segment(b,bio,it) for ((it).i=0,(b)=(bio)->vec; (it).i<1; (it).i++)
#define page_address(p) ((void *)(p)->bytes)
#define kmap_atomic(p) page_address(p)
#define kunmap_atomic(p) ((void)0)
static void *memchr_inv(void *ptr,int byte,size_t len) {
    u8 *p=ptr;
    for (size_t i=0;i<len;i++) if (p[i]!=byte) return p+i;
    return NULL;
}
static struct {
    int lookups, selected, maps, unmapped, live, slots, submitted, done, failed;
    int callbacks, issued, waits, warnings, software_xor, software_pq, recovered;
    int prep_refusals, denied_slot, no_resource, torn, stuck;
} logbook;
static jmp_buf trap;
static struct dma_device *dma_device_list;
static struct dma_chan_tbl_ent { Chan *chan; } table[DMA_TX_TYPE_END], *channel_table[DMA_TX_TYPE_END];
static int dmaengine_ref_count;
#define bit(n) (1u << (n))
#define dma_has_cap(n,mask) ((mask)&bit(n))
#define for_each_dma_cap_mask(n,m) for((n)=0;(n)<DMA_TX_TYPE_END;(n)++) \
    if ((n)!=DMA_INTERRUPT && (n)!=DMA_PRIVATE && (n)!=DMA_SLAVE)
#define for_each_online_cpu(cpu) for((cpu)=0;(cpu)<1;(cpu)++)
#define for_each_possible_cpu(cpu) for_each_online_cpu(cpu)
#define list_for_each_entry(x,head,node) for((x)=*(head); (x); (x)=(x)->following)
#define list_for_each_entry_safe(x,n,head,node) list_for_each_entry(x,head,node)
#define list_del_rcu(x) abort()
#define dev_to_node(d) ((d)->node)
#define NUMA_NO_NODE (-1)
#define cpumask_test_cpu(cpu,mask) ((cpu)==0)
#define mutex_lock(l) ((void)0)
#define mutex_unlock(l) ((void)0)
#define per_cpu_ptr(p,cpu) (p)
#define this_cpu_read(p) (logbook.lookups++, (p))
static int dma_chan_get(Chan *ch) { ch->client_count++; return 0; }

enum {DMA_TO_DEVICE, DMA_FROM_DEVICE, DMA_BIDIRECTIONAL};
static struct dmaengine_unmap_data *last_alloc;
static struct dmaengine_unmap_data *dmaengine_get_unmap_data(struct device *d,int n,int f) {
    assert(d && n<=24);
    logbook.selected++;
    if (logbook.no_resource) return NULL;
    struct dmaengine_unmap_data *m=calloc(1,sizeof(*m));
    assert(m);
    last_alloc=m;
    m->refs=1;
    logbook.live++;
    return m;
}
static dma_addr_t dma_map_page(struct device *d,struct page *p,unsigned off,size_t len,int dir) {
    assert(d && off+len<=PAGE_SIZE && p);
    logbook.maps++;
    return (uintptr_t)(p->bytes+off);
}
static void dma_set_unmap(Tx *tx,struct dmaengine_unmap_data *m) {
    assert(!tx->unmap); tx->unmap=m; m->refs++;
}
static void dmaengine_unmap_put(struct dmaengine_unmap_data *m) {
    if (m && --m->refs==0) {
        logbook.unmapped+=m->to_cnt+m->from_cnt+m->bidi_cnt;
        logbook.live--;
        if (m==last_alloc) last_alloc=NULL;
        free(m);
    }
}
#define txd_parent(t) ((t)->parent)
#define txd_next(t) ((t)->next)
#define txd_lock(t) ((void)0)
#define txd_unlock(t) ((void)0)
#define txd_chain(a,b) do { (a)->next=(b); (b)->parent=(a); } while (0)
#define txd_clear_parent(a) ((a)->parent=NULL)
#define to_mv_xor_chan(c) ((struct mv_xor_chan *)(c))
#define mv_desc_set_mode(d) ((void)0)
static struct mv_xor_desc_slot slots[16];
static Tx *fifo[16];
static int head,tail;
static int submit_slot(Tx *t) {
    assert(tail<16 && !t->parent);
    fifo[tail++]=t;
    return ++logbook.submitted;
}
static struct mv_xor_desc_slot *mv_chan_alloc_slot(struct mv_xor_chan *c) {
    if (logbook.denied_slot || logbook.stuck) {
        logbook.prep_refusals++;
        if (logbook.stuck && logbook.prep_refusals==8) longjmp(trap,2);
        logbook.denied_slot=0;
        return NULL;
    }
    assert(logbook.slots<16);
    struct mv_xor_desc_slot *s=&slots[logbook.slots++];
    s->async_tx.chan=&c->channel;
    s->async_tx.tx_submit=submit_slot;
    return s;
}
static int mv_xor_add_io_win(struct mv_xor_chan *c,dma_addr_t a) { assert(a); return 0; }
static void mv_desc_init(struct mv_xor_desc_slot *s,dma_addr_t d,size_t l,unsigned long flags) {
    s->dst=d; s->len=l;
}
static void mv_desc_set_src_addr(struct mv_xor_desc_slot *s,unsigned i,dma_addr_t addr) {
    assert(i<8); s->src[i]=addr; s->sources++;
}
static void dma_async_issue_pending(Chan *c) {
    logbook.issued++;
    while (head<tail) {
        Tx *t=fifo[head++];
        assert(t->chan==c && !t->complete && !t->parent && !t->next);
        struct mv_xor_desc_slot *s=(void *)t;
        size_t n=logbook.torn?s->len/2:s->len;
        for (size_t i=0;i<n;i++) {
            u8 x=0;
            for (unsigned j=0;j<s->sources;j++) x^=((u8 *)s->src[j])[i];
            ((u8 *)s->dst)[i]=x;
        }
        t->error=logbook.torn;
        t->complete=true;
        dmaengine_unmap_put(t->unmap);
        if (t->error) logbook.failed++;
        else {
            logbook.done++;
            if (t->callback) t->callback(t->callback_param);
        }
    }
}
static int dma_wait_for_async_tx(Tx *t) {
    logbook.waits++;
    dma_async_issue_pending(t->chan);
    assert(t->complete);
    return t->error?DMA_ERROR:DMA_COMPLETE;
}
static void xor_blocks(int cnt,size_t len,void *dst,void **sources) {
    logbook.software_xor++;
    for (int k=0;k<cnt;k++)
        for (size_t i=0;i<len;i++) ((u8 *)dst)[i]^=((u8 *)sources[k])[i];
}

/* Software stand-in for four-member RAID6 only, two data blocks. */
static u8 raid6_empty_zero_page[PAGE_SIZE], raid6_gfexp[256], raid6_gfinv[256];
static u8 mul2(unsigned x) { return ((x<<1)^((x&128)?0x1d:0))&255; }
static void syndrome(int disks,size_t len,void **v) {
    assert(disks==4);
    logbook.software_pq++;
    u8 *a=v[0],*b=v[1],*p=v[2],*q=v[3];
    for (size_t i=0;i<len;i++) {p[i]=a[i]^b[i]; q[i]=a[i]^mul2(b[i]);}
}
static void update_pq(int disks,int first,int last,size_t len,void **v) {
    assert(disks==4);
    logbook.software_pq++;
    u8 *a=v[0],*b=v[1],*p=v[2],*q=v[3];
    for (size_t i=0;i<len;i++) {p[i]^=a[i]^b[i]; q[i]^=a[i]^mul2(b[i]);}
}
static struct {
    void (*gen_syndrome)(int,size_t,void **);
    void (*xor_syndrome)(int,int,int,size_t,void **);
} raid6_call={syndrome,update_pq};
static void raid6_2data_recov(int disks,size_t len,int a,int b,void **v) {
    assert(disks==4 && a==0 && b==1);
    logbook.recovered++;
    u8 *d0=v[0],*d1=v[1],*p=v[2],*q=v[3],inv3[256];
    for (int i=0;i<256;i++) inv3[mul2(i)^i]=i;
    for (size_t i=0;i<len;i++) {d1[i]=inv3[p[i]^q[i]]; d0[i]=p[i]^d1[i];}
}
static void raid6_datap_recov(int disks,size_t len,int a,void **v) {
    assert(disks==4 && a==0);
    logbook.recovered++;
    u8 *d0=v[0],*d1=v[1],*p=v[2],*q=v[3];
    for (size_t i=0;i<len;i++) {d0[i]=q[i]^mul2(d1[i]); p[i]=d0[i]^d1[i];}
}
