// SPDX-License-Identifier: GPL-2.0-or-later
/* Check a same-page return at bias drain and one pinned sibling. */
static void probe(void)
{
	struct rx_queue test = {};
	mem01_pool_init(&test);
	assert(test.pool);
	int size;
	dma_addr_t d0,d1;
	unsigned sync = dev_sync;
	void *a=mem01_get_frag(&test,&d0,&size);
	void *b=mem01_get_frag(&test,&d1,&size);
	assert(size==1536 && (uintptr_t)b==(uintptr_t)a+2048);
	assert(d0==(uintptr_t)a+32 && d1==(uintptr_t)a+2080);
	mem01_take_frag(&test,b);
	page_pool_put_full_page(test.pool,virt_to_page(b),false);
	mem01_take_frag(&test,a);
	page_pool_put_full_page(test.pool,virt_to_page(a),false);
	assert(dev_sync==sync+1);
	assert(a==mem01_get_frag(&test,&d0,&size) && dev_sync==sync+2);
	assert(b==mem01_get_frag(&test,&d1,&size));
	mem01_take_frag(&test,a);
	mem01_take_frag(&test,b);
	page_pool_put_full_page(test.pool,virt_to_page(a),false);
	void *c=mem01_get_frag(&test,&d0,&size);
	assert(virt_to_page(c)!=virt_to_page(b));
	page_pool_put_full_page(test.pool,virt_to_page(b),false);
	mem01_take_frag(&test,c);
	page_pool_put_full_page(test.pool,virt_to_page(c),false);
	page_pool_destroy(test.pool);
	assert(!pools && !pages_out && !active_maps);
}
