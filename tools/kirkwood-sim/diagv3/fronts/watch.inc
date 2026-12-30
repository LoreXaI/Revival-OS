/* Synthetic UP, two known members, no hotplug, small LBAs. */
#include <linux/proc_fs.h>
#include <linux/blk-mq.h>
#ifdef CONFIG_SMP
#error UP observer only
#endif
struct front_event {
	u64 ns;
	u32 kind, lba, len, disk, reason, flags;
	u32 next[2], head[2], pending[2];
};
static struct front_event front_log[4096];
static unsigned front_count;
static bool front_enabled;

static struct front_event *front_append(u32 kind, u32 lba, u32 len,
					u32 disk, u32 reason, u32 flags)
{
	struct front_event *e;
	if (front_count >= ARRAY_SIZE(front_log))
		return NULL;
	e = &front_log[front_count++];
	e->ns = ktime_get_ns();
	e->kind = kind;
	e->lba = lba;
	e->len = len;
	e->disk = disk;
	e->reason = reason;
	e->flags = flags;
	return e;
}

static void front_md(u32 kind, struct r1bio *b, int disk, u32 reason)
{
	unsigned long irq;
	struct r1conf *conf = b->mddev->private;
	struct front_event *e;
	int d;
	u32 flags;

	if (!front_enabled)
		return;
	flags = b->master_bio->bi_opf;
	local_irq_save(irq);
	e = front_append(kind, b->sector, b->sectors, disk, reason,
			 !!(flags & REQ_META) + 2 * !!(flags & REQ_RAHEAD));
	if (kind == 1 && e && conf->raid_disks == 2) {
		for (d = 0; d < 2; d++) {
			struct raid1_info *m = &conf->mirrors[d];
			e->next[d] = m->next_seq_sect;
			e->head[d] = m->head_position;
			e->pending[d] = m->rdev ? atomic_read(&m->rdev->nr_pending) : ~0U;
		}
	}
	local_irq_restore(irq);
}

void front_scsi(u32 kind, struct request *rq, u32 result);
void front_scsi(u32 kind, struct request *rq, u32 result)
{
	struct gendisk *g;
	unsigned long irq;

	if (!front_enabled || req_op(rq) != REQ_OP_READ || !rq->q)
		return;
	g = rq->q->disk;
	if (!g || (strcmp(g->disk_name, "sdb") && strcmp(g->disk_name, "sdc")))
		return;
	local_irq_save(irq);
	front_append(kind, blk_rq_pos(rq) - 2048, blk_rq_sectors(rq),
		     g->disk_name[2] - 'b', result, 0);
	local_irq_restore(irq);
}

static ssize_t front_start(struct file *f, const char __user *p, size_t n, loff_t *off)
{
	if (front_enabled)
		return -EBUSY;
	memset(front_log, 0, sizeof(front_log));
	front_count = 0;
	front_enabled = true;
	return n;
}
static ssize_t front_stop(struct file *f, char __user *p, size_t n, loff_t *off)
{
	front_enabled = false;
	if (front_count == ARRAY_SIZE(front_log))
		return -EOVERFLOW;
	return simple_read_from_buffer(p, n, off, front_log, front_count * sizeof(front_log[0]));
}
static const struct proc_ops front_ops = {
	.proc_read = front_stop,
	.proc_write = front_start,
};
