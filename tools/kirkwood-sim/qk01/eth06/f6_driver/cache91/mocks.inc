/* SPDX-License-Identifier: GPL-2.0-only */
#include <errno.h>
#define PAGE_SIZE 4096
typedef unsigned gfp_t;
struct page_frag_cache {
	void *va;
	unsigned int size, offset, pfmemalloc;
};
static unsigned char pages[2];
static bool no_page;
static void *page_frag_alloc(struct page_frag_cache *p, unsigned len, gfp_t f)
{
	if (no_page)
		return NULL;
	if (!p->va || p->offset < len) {
		p->va = p->va == pages ? pages+1 : pages;
		p->offset = p->size;
	}
	p->offset -= len;
	return p->va;
}
static u32 stamp;
static bool no_time;
static unsigned clock_reads;
static int read_current_timer(unsigned long *now)
{
	clock_reads++;
	*now = stamp++;
	return no_time ? -ENXIO : 0;
}
static u64 sched_clock(void) { return ++clock_reads; }
static u64 mock_ns(void) { return ++clock_reads; }
#define ktime_get_ns() mock_ns()
