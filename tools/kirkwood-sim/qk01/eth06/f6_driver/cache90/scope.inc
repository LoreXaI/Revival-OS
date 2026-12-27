#if defined(CONFIG_SMP) || defined(CONFIG_PREEMPT_RT) || !defined(CONFIG_PREEMPT_NONE)
#error "cache90 scope requires the H3 UP kernel"
#endif

/* Static bank storage. Only the serving softirq on the sole CPU may own
 * the scope. Ignore interrupt context even if it interrupted this softirq.
 */
static struct cache90 *cache90_owner;
static u64 cache90_batches, cache90_flushes;
static unsigned int cache90_pre, cache90_demand;

static inline bool cache90_context(void)
{
	return in_serving_softirq() && !in_hardirq() && !in_nmi() &&
	       !irqs_disabled();
}

#define CACHE90_ADD(field, value) do {                          \
	struct cache90 *c90 = READ_ONCE(cache90_owner);             \
	if (unlikely(c90) && cache90_context())                     \
		c90->field += (value);                                  \
} while (0)

/* The sample does not reserve anything. Never hold a lock across the
 * actual refill or reclaim, which may take that same lock itself.
 */
static unsigned int cache90_depth(void)
{
	unsigned int n;

	local_lock_nested_bh(&napi_alloc_cache.bh_lock);
	n = READ_ONCE(this_cpu_ptr(&napi_alloc_cache)->skb_count);
	local_unlock_nested_bh(&napi_alloc_cache.bh_lock);
	return n;
}

struct cache90 *cache90_enter(struct cache90 *c, unsigned int demand)
{
	unsigned int n;

	if (!cache90_context() || READ_ONCE(cache90_owner)) {
		c->rejected++;
		return NULL;
	}
	n = cache90_depth();
	c->pre += n;
	c->pre_empty += !n;
	c->high += n >= 48;
	cache90_pre = n;
	cache90_demand = demand;
	if (demand) {
		c->opportunities++;
		c->shortfall += n < demand;
	}
	cache90_batches = c->batches;
	cache90_flushes = c->flushes;
	WRITE_ONCE(cache90_owner, c);
	return c;
}

void cache90_leave(struct cache90 *c)
{
	unsigned int n;

	WRITE_ONCE(cache90_owner, NULL);
	n = cache90_depth();
	c->post += n;
	c->post_empty += !n;
	if (c->batches != cache90_batches) {
		c->with_bulk++;
		c->empty_bulk += !cache90_pre;
		if (cache90_demand) {
			c->opportunity_bulk++;
			c->shortfall_bulk += cache90_pre < cache90_demand;
		}
	}
	if (c->flushes != cache90_flushes) {
		c->with_flush++;
		c->high_flush += cache90_pre >= 48;
	}
	c->valid++;
}
