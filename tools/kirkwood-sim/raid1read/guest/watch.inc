/* Only the single-core synthetic guest. Never enable on H3. */
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/ktime.h>
#include <linux/major.h>
struct rd_metrics {
	unsigned int calls, pages, ahead, found, win, fwin, cap, raw;
	unsigned int issued[2], done[2], peak[2], sectors[2], mismatch;
	u64 last, busy, joint, first[2], end[2], stamp;
};
static struct rd_metrics rd;
static bool watching;
void rd_guest_event(int d, int sectors, bool start);
void rd_guest_event(int d, int sectors, bool start)
{
	unsigned long flags;
	u64 now;
	if (!READ_ONCE(watching) || (unsigned)d > 1)
		return;
	local_irq_save(flags);
	now = ktime_get_ns();
	if (rd.issued[0] != rd.done[0] || rd.issued[1] != rd.done[1])
		rd.busy += now - rd.last;
	if (rd.issued[0] != rd.done[0] && rd.issued[1] != rd.done[1])
		rd.joint += now - rd.last;
	if (start) {
		if (!rd.issued[d])
			rd.first[d] = now - rd.stamp;
		rd.issued[d]++;
		rd.sectors[d] += sectors;
		rd.peak[d] = max(rd.peak[d], rd.issued[d] - rd.done[d]);
	} else {
		rd.end[d] = now - rd.stamp;
		if (rd.done[d] >= rd.issued[d])
			rd.mismatch++;
		rd.done[d]++;
	}
	rd.last = now;
	local_irq_restore(flags);
}
EXPORT_SYMBOL_GPL(rd_guest_event);

static void rd_ra(struct readahead_control *rac, unsigned long pages, unsigned long ahead)
{
	struct inode *inode = rac->mapping->host;
	if (!READ_ONCE(watching))
		return;
	if (S_ISBLK(inode->i_mode) && MAJOR(inode->i_rdev) == SCSI_DISK0_MAJOR)
		rd.raw++;
	if (!S_ISREG(inode->i_mode) || MAJOR(inode->i_sb->s_dev) != MD_MAJOR)
		return;
	rd.calls++;
	rd.pages += pages;
	rd.ahead += ahead;
	rd.win = max(rd.win, (unsigned int)pages);
	if (rac->ra)
		rd.fwin = max(rd.fwin, (unsigned int)rac->ra->ra_pages);
	rd.cap = inode_to_bdi(inode)->io_pages;
}

static int rd_show(struct seq_file *m, void *p)
{
	int i;
	WRITE_ONCE(watching, false);
	seq_printf(m, "TRACE %u %u %u %u %u %u %u %u %u %llu %llu\n",
		rd.calls,rd.pages,rd.ahead,rd.found,rd.win,rd.fwin,rd.cap,rd.raw,
		rd.mismatch,rd.busy,rd.joint);
	for (i=0;i<2;i++)
		seq_printf(m, "DISK %d %u %u %u %u %llu %llu\n", i,
			rd.issued[i],rd.done[i],rd.peak[i],rd.sectors[i],rd.first[i],rd.end[i]);
	return 0;
}
static int rd_open(struct inode *i, struct file *f)
{
	return single_open(f,rd_show,NULL);
}
static ssize_t rd_reset(struct file *f,const char __user *p,size_t n,loff_t *offset)
{
	WRITE_ONCE(watching, false);
	memset(&rd,0,sizeof(rd));
	rd.stamp=ktime_get_ns();
	WRITE_ONCE(watching,true);
	return n;
}
static const struct proc_ops rd_ops = {
	.proc_open=rd_open,.proc_read=seq_read,.proc_write=rd_reset,
	.proc_lseek=seq_lseek,.proc_release=single_release,
};
static int __init rd_init(void)
{
	return proc_create("rdwatch",0600,NULL,&rd_ops) ? 0 : -ENOMEM;
}
late_initcall(rd_init);
