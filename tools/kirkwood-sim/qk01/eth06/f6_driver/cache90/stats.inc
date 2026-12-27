/* One row each for sampled reclaim and refill turns, not per-packet data. */
static int cache90_row(char *buf, int at, const char *tag,
		       const struct cache90 *c)
{
	return sysfs_emit_at(buf, at, "%s %llu %llu %llu %llu %llu %llu "
			     "%llu %llu %llu %llu %llu %llu %llu %llu %llu "
			     "%llu %llu %llu %llu %llu %llu %llu %llu %llu\n",
			     tag, c->valid, c->rejected, c->pre, c->post,
			     c->pre_empty, c->post_empty, c->gets, c->batches,
			     c->heads, c->failed, c->puts, c->flushes,
			     c->referenced, c->fclone, c->poison,
			     c->high, c->with_bulk, c->empty_bulk,
			     c->with_flush, c->high_flush,
			     c->opportunities, c->shortfall,
			     c->opportunity_bulk, c->shortfall_bulk);
}
