// SPDX-License-Identifier: GPL-2.0-or-later
/* Host only. Check fragment ownership with the real Linux bias transitions. */
typedef struct page *netmem_ref;
typedef int gfp_t;
typedef long atomic_long_t;
#define atomic_long_read(v) (*(v))
#define atomic_long_set(v,n) (*(v)=(n))
#define atomic_long_sub_return(n,v) (*(v)-=(n))
#define netmem_get_pp_ref_count_ref(p) (&(p)->pp_ref_count)
#define netmem_to_page(p) (p)
#define __page_pool_page_can_be_recycled(p) true
#define GFP_ATOMIC 1
#define __GFP_NOWARN 2
#define BIAS_MAX (INT32_MAX >> 1)
#define max_t(t,a,b) ((t)(a) > (t)(b) ? (t)(a) : (t)(b))
#define EXPORT_SYMBOL(...)
#define alloc_stat_inc(...) ((void)0)
static bool warn_on(bool condition) { assert(!condition); return condition; }
#define WARN_ON(x) warn_on(x)
#define page_pool_get_dma_addr(page) ((uintptr_t)(page)->data)
#define page_address(page) ((void *)(page)->data)
#define offset_in_page(p) ((uintptr_t)(p)%4096)
#define virt_to_page(p) ((struct page *)((uintptr_t)(p)-offset_in_page(p)))
struct skb_shared_info { uint64_t align; };

struct page_pool {
	struct page_pool_params p;
	int refs;
	bool retired;
	netmem_ref frag_page;
	unsigned int frag_offset;
	long frag_users;
};
struct page {
	unsigned char data[4096];
	struct page_pool *pool;
	long pp_ref_count;
	unsigned int acquired;
};
static void pool_put(struct page_pool *pool);

static struct page *page_pool_alloc_netmems(struct page_pool *pool, gfp_t gfp)
{
	assert(!hard && !pool->retired);
	if (fail_alloc && !--fail_alloc) return NULL;
	struct page *page=aligned_alloc(4096,ALIGN(sizeof(*page),4096));
	page->pool=pool;
	page->acquired=0;
	page->pp_ref_count=1;
	if (!dma_map_page(NULL,page,0,4096,1)) { free(page);return NULL; }
	for (int i=0;i<256;i++)
		if (records[i].base == page->data) records[i].pool = pool;
	dev_sync++;
	pool->refs++;
	pages_out++;
	return page;
}

static void page_pool_dma_sync_for_cpu(struct page_pool *pool,struct page *page,int off,int len)
{
	assert(pool==page->pool && (off==0 || off==2048) && len==2048);
	assert(!(page->acquired & (1u<<(off/2048))) && mapped(page->data));
	page->acquired |= 1u<<(off/2048);
	cpu_sync++;
}

static void page_pool_dma_sync_for_device(struct page_pool *pool,struct page *page,unsigned len)
{
	assert(pool==page->pool && pool->p.offset==0 && pool->p.max_len==4096);
	assert(len==UINT_MAX && page->pp_ref_count==1 && page->acquired==3);
	assert(mapped(page->data) && !pool->retired);
	page->acquired=0;
	dev_sync++;
}

static void page_pool_return_page(struct page_pool *pool,struct page *page)
{
	assert(!hard && pool==page->pool && page->pp_ref_count==1);
	if (!pool->retired)
		dma_unmap_page(NULL,(uintptr_t)page->data,4096,1);
	assert(!mapped(page->data));
	free(page);
	pages_out--;
	pool_put(pool);
}

#undef BUILD_BUG_ON
#define BUILD_BUG_ON(x) assert(!(x))
#include "linux_frag.h"

static void page_pool_put_full_page(struct page_pool *pool,struct page *page,bool local)
{
	assert(!hard && pool==page->pool);
	if (page_pool_unref_netmem(page,1))
		return;
	if (local) { assert(soft && !pool->retired);direct++; }
	if (!pool->retired)
		page_pool_dma_sync_for_device(pool,page,-1);
	page_pool_return_page(pool,page);
}
