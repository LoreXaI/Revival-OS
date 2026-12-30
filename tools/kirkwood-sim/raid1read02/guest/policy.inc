/* ARM926 experiment only. No change to nominal per-file ra_pages. */
static unsigned long stream_limit(struct readahead_control *rac,
				  pgoff_t index, unsigned long base,
				  unsigned int cap_kib)
{
	struct file_ra_state *ra = rac->ra;
	struct inode *inode = rac->mapping->host;
	const unsigned long history = (16UL << 20) >> PAGE_SHIFT;
	unsigned long cap = cap_kib >> (PAGE_SHIFT - 10);
	pgoff_t miss;
	loff_t size;

	if (!cap_kib || cap <= base || !rac->file ||
	    !S_ISREG(inode->i_mode) || inode->i_sb->s_dev != MKDEV(MD_MAJOR, 0) ||
	    (rac->file->f_mode & FMODE_RANDOM) ||
	    ra->ra_pages != (128UL << 10) >> PAGE_SHIFT ||
	    ra->size < ra->ra_pages || ra->size != ra->async_size ||
	    index < history || !index ||
	    index - ((u64)ra->prev_pos >> PAGE_SHIFT) > ra->ra_pages)
		return base;
	size = i_size_read(inode);
	if (size < (32LL << 20))
		return base;

	/* Scan only on transition out of a saturated native window. */
	if (ra->size == ra->ra_pages) {
		/* Rate-limit cold misses to one native window per MiB. */
		if (index & (7 * ra->ra_pages))
			return base;
		rcu_read_lock();
		miss = page_cache_prev_miss(rac->mapping, index - 1, history + 1);
		rcu_read_unlock();
		if (index - miss <= history)
			return base;
	}

	return cap;
}
