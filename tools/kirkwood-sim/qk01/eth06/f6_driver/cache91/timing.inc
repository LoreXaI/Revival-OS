/* SPDX-License-Identifier: GPL-2.0-only */
/* Included after cache90_context(). H3 UP and PREEMPT_NONE only. */
struct c91_stamp {
	struct c91_time *bin;
	unsigned long start;
};

static bool c91_due(struct c91_time *b, unsigned int period)
{
	if (b->skip) {
		b->skip--;
		return false;
	}
	b->skip = period - 1;
	return true;
}

static void c91_record(struct c91_time *b, u64 value)
{
	if (!b->count || value < b->low)
		b->low = value;
	if (value > b->high)
		b->high = value;
	b->count++;
	b->total += value;
	b->zeros += !value;
}

static void c91_start(struct c91_stamp *s, struct c91_time *b, unsigned int period)
{
	s->bin = NULL;
	if (!c91_due(b, period))
		return;
	if (read_current_timer(&s->start))
		b->errors++;
	else
		s->bin = b;
}

static void c91_stop(struct c91_stamp *s)
{
	unsigned long end;

	if (!s->bin)
		return;
	if (read_current_timer(&end))
		s->bin->errors++;
	else
		c91_record(s->bin, (u32)(end - s->start));
}

/* Separate clock controls. No interrupt mask, no inferred CPU cycles. */
static void c91_pair(struct c91_turn *t)
{
	struct c91_time *b = &t->pair;
	unsigned long a, z;
	u64 x, y;

	if (!c91_due(b, 7))
		return;
	if (t->mode == 4) {
		if (read_current_timer(&a) || read_current_timer(&z))
			b->errors++;
		else
			c91_record(b, (u32)(z - a));
	} else {
		if (t->mode == 5) {
			x = sched_clock();
			y = sched_clock();
		} else {
			x = ktime_get_ns();
			y = ktime_get_ns();
		}
		if (y < x)
			b->errors++;
		else
			c91_record(b, y - x);
	}
}

static struct c91_turn *c91_active(void)
{
	struct cache90 *c = READ_ONCE(cache90_owner);

	if (!c || !cache90_context())
		return NULL;
	return container_of(c, struct c91_turn, base);
}

/* Scope shared by all eligible callbacks within a single driver turn. */
static struct c91_stamp c91_batch;
static u64 c91_boundaries;
static struct c91_work c91_pre;

static void c91_begin(struct c91_turn *t)
{
	c91_batch.bin = NULL;
	if (t->mode == 2) {
		c91_pre.gets = t->base.gets;
		c91_pre.puts = t->base.puts;
		c91_pre.pages = t->pages;
		c91_pre.consumed = t->tx_napi + t->tx_stock;
		c91_boundaries = t->first + t->roll;
		c91_start(&c91_batch, &t->plain, 31);
	} else if (t->mode >= 4) {
		c91_pair(t);
	}
}

static void c91_end(struct c91_turn *t)
{
	unsigned long end;

	if (c91_batch.bin) {
		int rc = read_current_timer(&end);
		bool event = t->base.batches != cache90_batches ||
			     t->base.flushes != cache90_flushes ||
			     t->first + t->roll != c91_boundaries;
		struct c91_time *bin = event ? &t->special : &t->plain;

		if (rc)
			bin->errors++;
		else {
			struct c91_work *w = &t->work[event];

			c91_record(bin, (u32)(end - c91_batch.start));
			w->gets += t->base.gets - c91_pre.gets;
			w->puts += t->base.puts - c91_pre.puts;
			w->pages += t->pages - c91_pre.pages;
			w->consumed += t->tx_napi + t->tx_stock - c91_pre.consumed;
		}
		c91_batch.bin = NULL;
	}
}

/* Read only the existing page cursor under the caller's bh_lock. No
 * accounting of a last reference, no pointer retained or exported. */
static noinline void *c91_frag_slow(struct page_frag_cache *nc, unsigned int len,
			    gfp_t flags)
{
	struct c91_turn *t = c91_active();
	struct c91_stamp watch = { 0 };
	void *before, *data;
	bool boundary;

	if (likely(!t))
		return page_frag_alloc(nc, len, flags);
	before = nc->va;
	boundary = !before || nc->offset < len;
	if (boundary && t->mode == 3)
		c91_start(&watch, &t->boundary, 7);
	data = page_frag_alloc(nc, len, flags);
	c91_stop(&watch);
	t->pages++;
	t->miss += !data;
	t->first += !before;
	t->roll += before && boundary;
	t->changed += data && before && before != nc->va;
	t->small += data && nc->size == PAGE_SIZE;
	t->emergency += data && nc->pfmemalloc;
	return data;
}

static __always_inline void *c91_frag(struct page_frag_cache *nc,
				      unsigned int len, gfp_t flags)
{
	if (likely(!READ_ONCE(cache90_owner)))
		return page_frag_alloc(nc, len, flags);
	return c91_frag_slow(nc, len, flags);
}
