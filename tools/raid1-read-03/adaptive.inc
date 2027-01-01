#ifdef REVIVAL_ADAPTIVE
/* The trial is strictly scoped to an open ext4 inode on md0.  No ABI
 * changes to struct file, the BDI, or the MD module. */
#include <linux/swap.h>
#include "../drivers/md/md.h"
static bool v3_warm, v3_short, v3_fence;
static unsigned long v3_until, v3_last_tick;
static pgoff_t v3_last_idx;

static void v3_cold(void)
{
	v3_warm = v3_short = false;
	v3_next = 0;
}

static bool v3_far(pgoff_t a, pgoff_t b)
{
	return (a > b ? a - b : b - a) > 96;
}

static bool v3_busy(struct inode *inode)
{
	struct gendisk *disk = inode->i_sb->s_bdev->bd_disk;
	struct mddev *md = disk->private_data;

	/* The open pin holds the mounted device. Never follow member pointers. */
	if (!md || READ_ONCE(md->gendisk) != disk || READ_ONCE(md->degraded) ||
	    test_bit(MD_RECOVERY_RUNNING, &md->recovery)) {
		v3_stat.md++;
		return true;
	}
	if (inode_is_open_for_write(inode) || mapping_writably_mapped(inode->i_mapping) ||
	    time_before(jiffies, v3_until)) {
		v3_stat.busy++;
		return true;
	}
	/* Free RAM alone falls at the cache turnover even on clean reads.
	 * With little free RAM, require a cushion of inactive file pages.
	 * Discount dirty/writeback pages conservatively, without a zone scan. */
	if (nr_free_pages() < READ_ONCE(totalreserve_pages) + 256 &&
	    global_node_page_state(NR_INACTIVE_FILE) <
	    2048 + global_node_page_state(NR_FILE_DIRTY) +
	    global_node_page_state(NR_WRITEBACK)) {
		v3_stat.low++;
		return true;
	}
	return false;
}

/* Return pages of additional submission, keeping the last native 32 as
 * the next window. A near miss only shortens re-training after a grant.
 * It never authorizes speculative I/O on the miss itself. */
static u32 v3_adapt(struct inode *inode, pgoff_t idx, bool valid, bool advised)
{
	unsigned long now = jiffies;
	unsigned int threshold, step;
	pgoff_t distance;

	if (advised || v3_stat.limit == 128 || v3_busy(inode)) {
		v3_cold();
		return 0;
	}
	if (time_after(now, v3_last_tick + 2 * HZ) ||
	    v3_far(idx, v3_next ? v3_next : v3_last_idx))
		v3_cold();
	v3_last_idx = idx;
	v3_last_tick = now;
	if (!valid) {
		v3_next = 0;
		return 0;
	}
	if (!v3_next || idx != v3_next) {
		v3_begin = idx;
		v3_short = v3_warm;
	}
	v3_next = idx + 32;
	threshold = v3_short ? 512 : 4160;
	distance = idx - v3_begin;
	if (distance < threshold)
		return 0;
	step = distance < threshold + 512 || v3_stat.limit == 256 ? 64 : 128;
	if (i_size_read(inode) < ((loff_t)idx + 32 + step) << PAGE_SHIFT)
		return 0;
	if (v3_short && distance == threshold)
		v3_stat.resumes++;
	if (step == 64)
		v3_stat.small++;
	v3_warm = true;
	return step;
}
#endif
