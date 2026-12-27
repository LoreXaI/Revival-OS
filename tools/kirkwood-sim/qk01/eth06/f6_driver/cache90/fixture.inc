/* Replace allocator and context primitives only. Core functions are extracted. */
#define CONFIG_PREEMPT_NONE 1
#define in_nmi() nmi
#define WRITE_ONCE(a,b) ((a)=(b))
#define this_cpu_ptr(x) (x)
#define local_lock_nested_bh(x) assert((*(x))++ == 0)
#define local_unlock_nested_bh(x) assert((*(x))-- == 1)
#define NAPI_SKB_CACHE_SIZE 64
#define NAPI_SKB_CACHE_HALF 32
#define NAPI_SKB_CACHE_BULK 16
#define kasan_mempool_poison_object(s) (!poison)
#define kasan_mempool_unpoison_object(s, size) ((void)0)
#define kmem_cache_free_bulk(cache,n,p) do { assert((n)==32); drains++; } while(0)
#define kmem_cache_alloc_bulk(cache,gfp,n,p) batch(n,p)
#define DEBUG_NET_WARN_ON_ONCE(x) assert(!(x))
#define in_softirq() soft
#define skb_unref(s) (!referenced)
#define trace_consume_skb(...)
#define SKB_FCLONE_UNAVAILABLE 0
#define __kfree_skb(s) (++clones)
#define skb_release_all(...)
static bool nmi, poison, referenced, fail_bulk;
static int drains, clones;
static struct napi_alloc_cache {
	unsigned int bh_lock, skb_count;
	void *skb_cache[NAPI_SKB_CACHE_SIZE];
} napi_alloc_cache;
static unsigned batch(unsigned n, void **p)
{
	assert(n==16);
	if (fail_bulk)
		return 0;
	for (unsigned i=0; i<n; i++)
		p[i] = &skbs[i];
	return n;
}
#include "kernel.h"

static void check_cache(void)
{
	struct cache90 a = {0}, b = {0};
	soft = false;
	assert(!cache90_enter(&b, 0));
	soft = true;
	irq_off = true;
	assert(!cache90_enter(&b, 0));
	irq_off = false;
	nmi = true;
	assert(!cache90_enter(&b, 0));
	nmi = false;
	hard = true;
	assert(!cache90_enter(&b, 0));
	hard = false;
	assert(cache90_enter(&a, 16)==&a);
	assert(!cache90_enter(&b, 0) && b.rejected==5);
	fail_bulk = true;
	assert(!napi_skb_cache_get());
	fail_bulk = false;
	for (unsigned i=0; i<16; i++)
		assert(napi_skb_cache_get());
	referenced = true;
	napi_consume_skb(&out,64);
	referenced = false;
	out.fclone = 1;
	napi_consume_skb(&out,64);
	out.fclone = 0;
	poison = true;
	napi_consume_skb(&out,64);
	poison = false;
	for (unsigned i=0; i<64; i++)
		napi_consume_skb(&skbs[i],64);
	cache90_leave(&a);
	assert(a.valid==1 && a.pre_empty==1 && !a.post_empty && a.post==32);
	assert(a.gets==16 && a.batches==2 && a.heads==16 && a.failed==1);
	assert(!a.high && a.with_flush==1 && !a.high_flush);
	assert(a.with_bulk==1 && a.empty_bulk==1);
	assert(a.opportunities==1 && a.shortfall==1);
	assert(a.opportunity_bulk==1 && a.shortfall_bulk==1);
	assert(a.puts==64 && a.flushes==1 && drains==1);
	assert(a.referenced==1 && a.fclone==1 && a.poison==1 && clones==1);
	assert(napi_skb_cache_get() && a.gets==16 && !cache90_owner);
	assert(cache90_enter(&b, 0)==&b);
	napi_consume_skb(&out,0);
	cache90_leave(&b);
	assert(b.pre==31 && b.post==31 && !b.puts && !napi_alloc_cache.bh_lock);
	/* high + flush, high + no flush, low + no flush */
	for (int i=0; i<17; i++)
		napi_consume_skb(&skbs[i],64);
	assert(cache90_enter(&b, 0)==&b);
	cache90_leave(&b);
	assert(cache90_enter(&b, 0)==&b);
	for (int i=17; i<33; i++)
		napi_consume_skb(&skbs[i],64);
	cache90_leave(&b);
	assert(b.valid==3 && b.high==2 && b.with_flush==1 && b.high_flush==1);
	assert(b.pre==31+48+48 && b.post==31+48+32);
	/* Nonempty pre + bulk and empty pre + no bulk */
	assert(cache90_enter(&b, 0)==&b);
	for (int i=0; i<48; i++)
		assert(napi_skb_cache_get());
	cache90_leave(&b);
	assert(cache90_enter(&b, 0)==&b);
	cache90_leave(&b);
	assert(b.valid==5 && b.pre_empty==1 && b.with_bulk==1 && !b.empty_bulk);
	assert(!napi_alloc_cache.skb_count && !napi_alloc_cache.bh_lock);
	assert(!cache90_owner && !b.opportunities && !b.opportunity_bulk);

	/* Nonempty pre and demand > pre, equality, partial turn, false positive. */
	struct cache90 c = {0};
	napi_consume_skb(&out,64);
	assert(cache90_enter(&c, 2)==&c);
	assert(napi_skb_cache_get() && napi_skb_cache_get());
	cache90_leave(&c);
	assert(!c.pre_empty && c.shortfall_bulk==1 && c.opportunity_bulk==1);
	assert(cache90_enter(&c, 15)==&c);
	for (int i=0; i<15; i++)
		assert(napi_skb_cache_get());
	cache90_leave(&c);
	assert(c.shortfall==1 && c.opportunities==2);
	assert(cache90_enter(&c, 1)==&c);
	cache90_leave(&c);
	assert(c.shortfall==2 && c.opportunities==3 && c.shortfall_bulk==1);
}
