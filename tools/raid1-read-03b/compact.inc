/* ARM EABI. Keep only the native 32-page tail in file_ra_state. */
#include <linux/major.h>
#include <linux/magic.h>
#include <linux/swap.h>
#include "../drivers/md/md.h"
static_assert(PAGE_SIZE == 4096 && offsetof(struct file_ra_state, seq_pages) == 20 &&
	      offsetof(struct file_ra_state, prev_pos) == 24 && sizeof(struct file_ra_state) == 32);

static noinline unsigned int rr_step(struct readahead_control *rac,
				    unsigned long req, bool expected)
{
	struct file_ra_state *ra = rac->ra;
	struct inode *inode = rac->mapping->host;
	struct super_block *sb = inode->i_sb;
	struct gendisk *disk;
	struct mddev *md;
	pgoff_t index = readahead_index(rac);
	s64 delta = (s64)index - ((s64)ra->prev_pos >> PAGE_SHIFT);
	unsigned int credit, step = 0;

	if (!rac->file || ra != &rac->file->f_ra)
		return 0;
	credit = READ_ONCE(ra->seq_pages);
	if (sb->s_magic != EXT4_SUPER_MAGIC || MAJOR(sb->s_dev) != MD_MAJOR ||
	    !S_ISREG(inode->i_mode) || mapping_min_folio_order(rac->mapping) ||
	    req > 32 || ra->ra_pages != 32 || delta < -64 || delta > 64 ||
	    (rac->file->f_mode & (FMODE_RANDOM | FMODE_NOREUSE | FMODE_WRITE)))
		credit = 0;
	else if (!expected || delta < 0 || delta > 32 || ra->size != 32 || ra->async_size != 32)
		credit -= min(credit, 32U);
	else if (credit < 4160)
		credit += 32;
	else {
		disk = sb->s_bdev->bd_disk;
		md = disk->private_data;
		if (!md || READ_ONCE(md->gendisk) != disk || READ_ONCE(md->level) != 1 ||
		    READ_ONCE(md->degraded) || test_bit(MD_RECOVERY_RUNNING, &md->recovery) ||
		    READ_ONCE(inode_to_bdi(inode)->ra_pages) != 32 ||
		    inode_is_open_for_write(inode) || mapping_writably_mapped(rac->mapping) ||
		    i_size_read(inode) < ((loff_t)index + 160) << PAGE_SHIFT ||
		    (nr_free_pages() < READ_ONCE(totalreserve_pages) + 256 &&
		     global_node_page_state(NR_INACTIVE_FILE) < totalram_pages() / 32 +
		     global_node_page_state(NR_FILE_DIRTY) + global_node_page_state(NR_WRITEBACK)))
			credit = 0;
		else {
			step = credit == 4160 ? 64 : 128;
			credit = 4192;
		}
	}
	WRITE_ONCE(ra->seq_pages, credit);
	return step;
}
