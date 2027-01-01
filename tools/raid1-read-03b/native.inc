/* H3 only. Credit counts expected marker renewals, not bytes delivered.
 * Use the existing hole before prev_pos on ARM EABI. */
#include <linux/major.h>
#include <linux/magic.h>
#include <linux/swap.h>
#include "../drivers/md/md.h"
static_assert(PAGE_SIZE == 4096 && offsetof(struct file_ra_state, seq_pages) == 20 &&
	      offsetof(struct file_ra_state, prev_pos) == 24 && sizeof(struct file_ra_state) == 32);

#define RR_READY 4160U
#define RR_OWN BIT(31)

enum rr_reason { RR_TRAIN, RR_BREAK, RR_MD, RR_BUSY, RR_LOW, RR_EOF, RR_GO };

static noinline enum rr_reason rr_decide(struct readahead_control *rac,
		unsigned long req, unsigned int credit)
{
	struct file_ra_state *ra = rac->ra;
	struct inode *inode = rac->mapping->host;
	struct super_block *sb = inode->i_sb;
	struct gendisk *disk;
	struct mddev *md;

	if (req > 32 || ra->ra_pages != 32 || ra->size < 32 ||
	    (ra->size != 32 && !(credit & RR_OWN)) ||
	    (rac->file->f_mode & (FMODE_RANDOM | FMODE_NOREUSE | FMODE_WRITE)) ||
	    readahead_index(rac) - ((u64)ra->prev_pos >> PAGE_SHIFT) > 32 ||
	    sb->s_magic != EXT4_SUPER_MAGIC || MAJOR(sb->s_dev) != MD_MAJOR ||
	    !S_ISREG(inode->i_mode) || mapping_min_folio_order(rac->mapping))
		return RR_BREAK;
	if ((credit & ~RR_OWN) < RR_READY)
		return RR_TRAIN;
	if (READ_ONCE(inode_to_bdi(inode)->ra_pages) != 32)
		return RR_BREAK;
	disk = sb->s_bdev->bd_disk;
	md = disk->private_data;
	if (!md || READ_ONCE(md->gendisk) != disk || READ_ONCE(md->level) != 1 ||
	    READ_ONCE(md->degraded) || test_bit(MD_RECOVERY_RUNNING, &md->recovery))
		return RR_MD;
	if (inode_is_open_for_write(inode) || mapping_writably_mapped(rac->mapping))
		return RR_BUSY;
	if (nr_free_pages() < READ_ONCE(totalreserve_pages) + 256 &&
	    global_node_page_state(NR_INACTIVE_FILE) < totalram_pages() / 32 +
	    global_node_page_state(NR_FILE_DIRTY) + global_node_page_state(NR_WRITEBACK))
		return RR_LOW;
	if (i_size_read(inode) < ((loff_t)ra->start + 128) << PAGE_SHIFT)
		return RR_EOF;
	return RR_GO;
}

/* Never grant on a gap. Preserve only evidence from earlier windows.
 * Exactly one previous 128 KiB read may be late. */
static inline unsigned int rr_left(struct file_ra_state *ra, pgoff_t index,
				   bool tolerant)
{
	unsigned int earned = READ_ONCE(ra->seq_pages) & ~RR_OWN;
	u64 prev = (u64)ra->prev_pos >> PAGE_SHIFT;

	if (index >= prev && index - prev <= 32)
		return earned;
	if (tolerant && prev > index && prev - index <= 32 && earned >= 32)
		return earned - 32;
	return 0;
}

/* A standalone read may return without replacing the old window. */
static noinline void rr_miss(struct readahead_control *rac, bool standalone)
{
	struct file_ra_state *ra = rac->ra;
	unsigned int before, after;

	if (!rac->file || ra != &rac->file->f_ra)
		return;
	before = READ_ONCE(ra->seq_pages);
	after = rr_left(ra, readahead_index(rac), @TOLERANT@);
	if (standalone)
		after |= before & RR_OWN;
	if (before != after)
		WRITE_ONCE(ra->seq_pages, after);
}
