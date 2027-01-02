/* SPDX-License-Identifier: GPL-2.0 */
/* Synthetic md0 guest only. Single vCPU, PREEMPT_NONE. No I/O during probe. */
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/uaccess.h>
#include <linux/init.h>
struct align_event {
	unsigned int pid, id, index, req, pages, size, async, start, credit;
	int prev;
	char kind;
};
static struct align_event align_log[1024];
static unsigned int align_count, align_serial, align_id[16];
static struct file_ra_state *align_ra[16];
static bool align_on;

void align_mark(struct address_space *, struct file_ra_state *, char,
		unsigned long, unsigned long);
void align_mark(struct address_space *m, struct file_ra_state *ra, char kind,
		unsigned long idx, unsigned long req)
{
	unsigned int i;
	if (!align_on || !m || !m->host || m->host->i_sb->s_dev != MKDEV(MD_MAJOR, 0)
	    || i_size_read(m->host) != (40U << 20))
		return;
	for (i = 0; i < ARRAY_SIZE(align_ra); i++)
		if (align_ra[i] == ra || !align_ra[i])
			break;
	if (i == ARRAY_SIZE(align_ra) || align_count >= ARRAY_SIZE(align_log)) {
		align_count = ARRAY_SIZE(align_log) + 1;
		return;
	}
	if (!align_ra[i] || kind == 'I') {
		align_ra[i] = ra;
		align_id[i] = ++align_serial;
	}
	align_log[align_count++] = (struct align_event){
		current->pid, align_id[i], idx, req, ra->ra_pages, ra->size,
		ra->async_size, ra->start, ra->grow_pages, ra->prev_pos >> PAGE_SHIFT, kind
	};
}

static int align_show(struct seq_file *s, void *unused)
{
	unsigned int i;
	align_on = false;
	seq_printf(s, "TRACE %u\n", align_count);
	for (i = 0; i < min_t(unsigned int, align_count, ARRAY_SIZE(align_log)); i++) {
		const struct align_event *e = &align_log[i];
		seq_printf(s, "EV %c %u %u %u %u %u %u %u %u %d %u\n",
			   e->kind, e->pid, e->id, e->index, e->req, e->pages, e->size,
			   e->async, e->start, e->prev, e->credit);
	}
	return 0;
}
static ssize_t align_arm(struct file *f, const char __user *b, size_t n, loff_t *offset)
{
	align_count = 0;
	align_on = true;
	return n;
}
static int align_open(struct inode *i, struct file *f)
{
	return single_open(f, align_show, NULL);
}
static const struct proc_ops align_ops = {
	.proc_open = align_open, .proc_write = align_arm,
	.proc_read = seq_read, .proc_lseek = seq_lseek, .proc_release = single_release
};
static int __init align_init(void)
{
	return proc_create("align_trace", 0600, NULL, &align_ops) ? 0 : -ENOMEM;
}
late_initcall(align_init);
