// SPDX-License-Identifier: GPL-2.0-only
/* QK-01 ARM926 UP only. Diagnostics stay enabled until guest shutdown.
 * The issue callback detaches after the last of two synthetic arms fires. */
#include <linux/module.h>
#include <linux/tracepoint.h>
#include <linux/blk-mq.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/workqueue.h>
#include <linux/timekeeping.h>
#include <trace/events/block.h>

/* Mode 0 is an inert control; 1 registers issue only; 2 all three. */
static unsigned int mode = 2;
module_param(mode, uint, 0400);
static unsigned long long seq0, seq1;
module_param(seq0, ullong, 0400);
module_param(seq1, ullong, 0400);
static atomic_t bios, md_bios, issued, other, ignored, completed, errors;
static atomic_t armed[2], delivered[2], ready, detached;
static u64 start_ns[2], lag_ns[2];
static void deliver(struct work_struct *work);
static DECLARE_WORK(first, deliver);

static void issue(void *data, struct request *rq)
{
	struct gendisk *d;
	int i;

	if (!atomic_read(&ready))
		return;
	atomic_inc(&issued);
	d = rq->q->disk;
	if (!d || d->major != 8 || (d->first_minor != 16 && d->first_minor != 32)) {
		atomic_inc(&other);
		return;
	}
	i = d->first_minor == 32;
	if (READ_ONCE(d->diskseq) != (i ? seq1 : seq0) ||
	    (req_op(rq) != REQ_OP_READ && req_op(rq) != REQ_OP_WRITE)) {
		atomic_inc(&ignored);
		return;
	}
	if (atomic_cmpxchg(&armed[i], 1, 0) == 1) {
		start_ns[i] = ktime_get_ns();
		schedule_work(&first);
	}
}

static void bio_queued(void *data, struct bio *bio)
{
	atomic_inc(&bios);
	if (MAJOR(bio_dev(bio)) == 9)
		atomic_inc(&md_bios);
}

static void complete_io(void *data, struct request *rq, blk_status_t err,
			unsigned int bytes)
{
	atomic_inc(&completed);
	if (err)
		atomic_inc(&errors);
}

static struct qk_hook {
	const char *name;
	void *fn;
	struct tracepoint *tp;
} hooks[] = {
	{"block_bio_queue", bio_queued},
	{"block_rq_complete", complete_io},
	{"block_rq_issue", issue},
};

static void locate(struct tracepoint *tp, void *unused)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(hooks); i++)
		if (!strcmp(tp->name, hooks[i].name))
			hooks[i].tp = tp;
}

static void deliver(struct work_struct *work)
{
	int i;

	for (i = 0; i < 2; i++)
		if (!atomic_read(&armed[i]) && !atomic_read(&delivered[i])) {
			lag_ns[i] = ktime_get_ns() - start_ns[i];
			atomic_inc(&delivered[i]);
		}
	if (atomic_read(&delivered[0]) && atomic_read(&delivered[1]) &&
	    !atomic_read(&detached)) {
		int rc = tracepoint_probe_unregister(hooks[2].tp, issue, NULL);

		tracepoint_synchronize_unregister();
		atomic_set(&detached, rc ? -1 : 1);
	}
}

static int show(struct seq_file *m, void *p)
{
	flush_work(&first);
	seq_printf(m, "%d %d %d %d %d %d %d %d %d %d %llu %llu\n",
		   atomic_read(&bios), atomic_read(&md_bios), atomic_read(&issued),
		   atomic_read(&other), atomic_read(&ignored), atomic_read(&completed),
		   atomic_read(&errors), atomic_read(&delivered[0]),
		   atomic_read(&delivered[1]), atomic_read(&detached),
		   lag_ns[0], lag_ns[1]);
	return 0;
}

static int __init qk_start(void)
{
	int i, lo = mode == 2 ? 0 : (mode ? 2 : 3), rc = -ENOENT;

	if (mode > 2 || !seq0 || !seq1 || seq0 == seq1 || num_possible_cpus() != 1)
		return -EINVAL;
	check_trace_callback_type_block_rq_issue(issue);
	check_trace_callback_type_block_bio_queue(bio_queued);
	check_trace_callback_type_block_rq_complete(complete_io);
	for_each_kernel_tracepoint(locate, NULL);
	for (i = lo; i < ARRAY_SIZE(hooks); i++) {
		rc = -ENOENT;
		if (!hooks[i].tp)
			goto undo;
		rc = tracepoint_probe_register(hooks[i].tp, hooks[i].fn, NULL);
		if (rc)
			goto undo;
	}
	if (!proc_create_single("qk_first", 0400, NULL, show)) {
		rc = -ENOMEM;
		goto undo;
	}
	atomic_set(&armed[0], 1);
	atomic_set(&armed[1], 1);
	atomic_set(&ready, 1);
	return 0;
undo:
	while (i-- > lo)
		tracepoint_probe_unregister(hooks[i].tp, hooks[i].fn, NULL);
	tracepoint_synchronize_unregister();
	return rc;
}
module_init(qk_start);
MODULE_LICENSE("GPL");
