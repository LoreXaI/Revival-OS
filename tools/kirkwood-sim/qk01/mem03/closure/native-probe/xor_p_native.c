// SPDX-License-Identifier: GPL-2.0-only
/* TS-419P+ lab only, Linux 6.12.119. One writer, one outstanding transfer.
 * Insertion registers an idle endpoint. No unload on this target.
 */
#include <linux/module.h>
#include <linux/raid/xor.h>
#include <linux/capability.h>
#include <linux/completion.h>
#include <linux/cred.h>
#include <linux/device.h>
#include <linux/dmaengine.h>
#include <linux/dma-mapping.h>
#include <linux/ktime.h>
#include <linux/gfp.h>
#include <linux/unaligned.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/sched/cputime.h>
#include <linux/sched/signal.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/uaccess.h>

#define GUARD 64
#define SLOTS 8
#define DEADLINE_NS (10ULL * NSEC_PER_SEC)
#define WAIT_MS 500
#define POISON 0xa5

static const struct provider {
	const char *mode, *channel, *owner;
} providers[] = {
	{ "cpu", "none", "none" },
	{ "dma0", "dma0chan0", "f1060800.xor" },
};

struct xl_request {
	unsigned int mode, nsrc, size, reps, depth;
	unsigned int src, dst, slots, stride, chunk, chunks;
	bool inject;
};

struct xl_result {
	struct xl_request req;
	unsigned int seq, issued, completed, maps, unmaps, callbacks, checked;
	unsigned int cb_after_return;
	u64 start, end, cpu, map_ns, prep_ns, submit_to_cb_ns, unmap_ns;
	u64 submit_ns, drain_ns;
	unsigned long voluntary, involuntary;
	u64 setup_ns, restore_ns, stamp_ns, cpu_xor_ns, scan_ns, verify_ns;
	unsigned int restored, scanned, bad_reqs, bad_bytes, first_req;
	int first_byte;
	int error;
	bool matched, verified, held;
};

static DEFINE_MUTEX(lock);
static struct xl_result last;
static bool sealed;

struct xl_transfer {
	struct completion done;
	u64 submitted, returned, cb_ns;
	dma_cookie_t cookie;
	unsigned int mapped;
	dma_addr_t addr[4];
};

/* Keep the single transfer resident on any ambiguous completion. */
static struct {
	struct dma_chan *chan;
	struct xl_transfer work;
	u8 *area[4][SLOTS]; /* independently contiguous chunks */
	u8 *cell[4], *p[4];      /* whole slot and exact payload, destination first */
} job;

static int decimal(const char *s, unsigned int *v)
{
	const char *p;

	if (!s || !*s || *s == '0')
		return -EINVAL;
	for (p = s; *p; ++p)
		if (*p < '0' || *p > '9')
			return -EINVAL;
	return kstrtouint(s, 10, v);
}

/* No arbitrary transfers. Eight identical slots, 8 MiB per command. */
static int parse(char *s, struct xl_request *q)
{
	char *mode = strsep(&s, " ");
	char *op = strsep(&s, " ");
	char *size = strsep(&s, " ");
	char *reps = strsep(&s, " ");

	if (!s || strcmp(s, "00 reuse8 1") ||
	    decimal(size, &q->size) || decimal(reps, &q->reps) ||
	    (q->size != 4096 && q->size != 16384) ||
	    q->reps != (8U << 20) / q->size)
		return -EINVAL;
	q->mode = !strcmp(mode, "dma0");
	q->inject = !strcmp(op, "badp");
	if ((!q->mode && strcmp(mode, "cpu")) ||
	    (!q->inject && strcmp(op, "checkp")))
		return -EINVAL;
	q->nsrc = 3;
	q->depth = 1;
	q->slots = SLOTS;
	q->chunks = q->slots;
	q->stride = ALIGN(q->size + 2 * GUARD + 1, GUARD);
	q->chunk = q->stride;
	return 0;
}

static bool exact(struct dma_chan *c, void *arg)
{
	const struct provider *p = arg;
	struct dma_device *d = c->device;

	return d && d->dev && d->dev->driver && c->dev && !c->chan_id &&
	       !strcmp(dev_driver_string(d->dev), "mv_xor") &&
	       !strcmp(dev_name(d->dev), p->owner) &&
	       !strcmp(dma_chan_name(c), p->channel) &&
	       dmaengine_get_dma_device(c) == d->dev &&
	       d->device_prep_dma_memcpy && d->device_prep_dma_xor &&
	       d->max_xor == 8 && d->device_tx_status && d->device_issue_pending;
}

static u32 step(u32 x)
{
	x ^= x << 13;
	x ^= x >> 17;
	return x ^ (x << 5);
}

static void select_slot(const struct xl_request *q, unsigned int slot)
{
	unsigned int i;

	for (i = 0; i <= q->nsrc; ++i) {
		job.cell[i] = job.area[i][slot];
		job.p[i] = job.cell[i] + GUARD + (i ? q->src : q->dst);
	}
}

/* Four disjoint allocations per slot: dst, P, D0, D1. For badp inject
 * one bit at the first byte, one in the interior, one at the last byte,
 * on three different slots. The oracle below works in byte coordinates.
 */
static u32 corrupt(const struct xl_request *q, unsigned int slot, unsigned int k)
{
	if (!q->inject)
		return 0;
	if (!slot && !k)
		return 1;
	if (slot == 3 && k == q->size / 2)
		return 0x4000;
	if (slot == 7 && k == q->size - 4)
		return 0x80000000;
	return 0;
}

static int pattern_slot(const struct xl_request *q, unsigned int slot, bool verify)
{
	u32 a = 0x437aa236 ^ (slot << 2), b = 0xa6c7492d ^ (slot << 3);
	unsigned int k, final = q->reps - q->slots + slot + 1;

	for (k = 0; k < q->size; k += 4) {
		u32 fault = corrupt(q, slot, k);
		u32 d0, d1, p;

		a = step(a);
		b = step(b);
		d0 = a;
		d1 = b;

		if (verify && !k)
			d0 = final;
		if (verify && k == q->size - 4)
			d0 = ~final;
		p = d0 ^ d1 ^ fault;
		if (!verify) {
			put_unaligned_le32(p, job.p[1] + k);
			put_unaligned_le32(d0, job.p[2] + k);
			put_unaligned_le32(d1, job.p[3] + k);
		} else if (get_unaligned_le32(job.p[0] + k) != fault ||
			   get_unaligned_le32(job.p[1] + k) != p ||
			   get_unaligned_le32(job.p[2] + k) != d0 ||
			   get_unaligned_le32(job.p[3] + k) != d1) {
			return -EILSEQ;
		}
	}
	return 0;
}

static int pattern(const struct xl_request *q, bool verify)
{
	unsigned int i, slot, before;
	int err;

	for (slot = 0; slot < q->slots; ++slot) {
		if (fatal_signal_pending(current))
			return -EINTR;
		select_slot(q, slot);
		if (verify) {
			for (i = 0; i <= q->nsrc; ++i) {
				before = GUARD + (i ? q->src : q->dst);
				if (memchr_inv(job.cell[i], POISON, before) ||
				    memchr_inv(job.p[i] + q->size, POISON,
					       q->stride - before - q->size))
					return -EILSEQ;
			}
		}
		err = pattern_slot(q, slot, verify);
		if (err)
			return err;
		cond_resched();
	}
	return 0;
}

static void finished(void *arg)
{
	struct xl_transfer *work = arg;

	work->cb_ns = ktime_get_ns();
	complete(&work->done);
}

static void unmap(struct xl_result *r, struct xl_transfer *work)
{
	u64 start = ktime_get_ns();

	while (work->mapped) {
		unsigned int n = --work->mapped;

		dma_unmap_single(job.chan->device->dev, work->addr[n], r->req.stride,
				 n ? DMA_TO_DEVICE : DMA_BIDIRECTIONAL);
		++r->unmaps;
	}
	r->unmap_ns += ktime_get_ns() - start;
}

/* The driver can start the first descriptor inside submit. Do not retain
 * a descriptor pointer past that call. Only this slot's callback signals it.
 */
static int submit(struct xl_result *r, struct xl_transfer *work)
{
	const unsigned int size = r->req.size;
	struct dma_chan *c = job.chan;
	struct dma_device *d = c->device;
	struct dma_async_tx_descriptor *tx;
	unsigned long flags = DMA_PREP_INTERRUPT | DMA_CTRL_ACK;
	dma_addr_t bus[4];
	unsigned int n, j;
	u64 t, stamp;
	int err = -EIO;

	reinit_completion(&work->done);
	t = ktime_get_ns();
	/* Transfer ownership of the entire aligned slot. Source is read-only.
	 * Destination guards must survive both cache transitions. Keep
	 * addresses returned by map separate from interior bus addresses.
	 */
	for (n = 0; n <= r->req.nsrc; ++n) {
		dma_addr_t addr = dma_map_single(d->dev, job.cell[n], r->req.stride,
						 n ? DMA_TO_DEVICE : DMA_BIDIRECTIONAL);

		if (dma_mapping_error(d->dev, addr))
			goto unmap;
		work->addr[n] = addr;
		bus[n] = addr + GUARD;
		++r->maps;
		++work->mapped;
		if (!IS_ALIGNED(addr, GUARD) ||
		    (u64)addr + r->req.stride - 1 > U32_MAX) {
			err = -ERANGE;
			goto unmap;
		}
		for (j = 0; j < n; ++j) {
			if ((u64)addr < (u64)work->addr[j] + r->req.stride &&
			    (u64)work->addr[j] < (u64)addr + r->req.stride) {
				err = -EADDRINUSE;
				goto unmap;
			}
		}
	}
	stamp = ktime_get_ns();
	r->map_ns += stamp - t;
	tx = d->device_prep_dma_xor(c, bus[0], &bus[1], 3, size, flags);
	if (!tx) {
		err = -ENOSPC;
		goto unmap;
	}
	tx->callback_result = NULL;
	tx->callback = finished;
	tx->callback_param = work;
	work->submitted = ktime_get_ns();
	r->prep_ns += work->submitted - stamp;
	work->cookie = dmaengine_submit(tx);
	work->returned = ktime_get_ns();
	r->submit_ns += work->returned - work->submitted;
	if (dma_submit_error(work->cookie)) {
		r->held = true;
		return -EIO;
	}
	++r->issued;
	return 0;
unmap:
	unmap(r, work);
	return err;
}

/* Never cast the destination into the explicit source list. */
static void cpu_xor(const struct xl_request *q)
{
	void *src[] = { job.p[2], job.p[3] };

	xor_blocks(2, q->size, job.p[0], src);
}

static u64 writer_time(void)
{
	u64 u, s;

	task_cputime_adjusted(current, &u, &s);
	return u + s;
}

/* Stamp D0 and recompute the matching P words. Rotate all eight slots.
 * The copy is charged identically: in-place initial state on CPU, and
 * a non-zero anti-stale canary for a separate DMA destination. */
static void restore(struct xl_result *r, unsigned int stamp)
{
	const struct xl_request *q = &r->req;
	unsigned int slot = (stamp - 1) & (q->slots - 1), k;
	u64 t = ktime_get_ns(), middle;

	select_slot(q, slot);
	for (k = 0; k < q->size; k += q->size - 4) {
		u32 v = k ? ~stamp : stamp;

		put_unaligned_le32(v, job.p[2] + k);
		put_unaligned_le32(v ^ get_unaligned_le32(job.p[3] + k) ^
				   corrupt(q, slot, k), job.p[1] + k);
	}
	middle = ktime_get_ns();
	r->stamp_ns += middle - t;
	memcpy(job.p[0], job.p[1], q->size);
	r->restore_ns += ktime_get_ns() - middle;
	++r->restored;
}

/* Read every word once, even after finding a mismatch. Derive the
 * expected first corrupt byte independently of the injection code. */
static int scan(struct xl_result *r, unsigned int stamp)
{
	const struct xl_request *q = &r->req;
	unsigned int slot = (stamp - 1) & 7, k, j, count = 0;
	unsigned int actual = 0, expected = 0;
	int first = -1, want = -1;
	u64 t = ktime_get_ns();

	if (q->inject) {
		switch (slot) {
		case 0: want = 0; expected = 1; break;
		case 3: want = q->size / 2 + 1; expected = 64; break;
		case 7: want = q->size - 1; expected = 128; break;
		}
	}
	for (k = 0; k < q->size; k += 4) {
		u32 v = READ_ONCE(*(u32 *)(job.p[0] + k));

		if (!v)
			continue;
		for (j = 0; j < 4; ++j) {
			u8 byte = v >> (j * 8);

			if (!byte)
				continue;
			if (!count++) {
				first = k + j;
				actual = byte;
			}
		}
	}
	if (count && !r->bad_reqs) {
		r->first_req = stamp;
		r->first_byte = first;
	}
	r->bad_reqs += !!count;
	r->bad_bytes += count;
	r->scanned += q->size;
	r->scan_ns += ktime_get_ns() - t;
	if (count != (want >= 0) || first != want || actual != expected)
		return -EILSEQ;
	++r->checked;
	return 0;
}

static int drain(struct xl_result *r, struct xl_transfer *work)
{
	u64 start = ktime_get_ns();

	r->held = true;
	dma_async_issue_pending(job.chan);
	if (!wait_for_completion_timeout(&work->done, msecs_to_jiffies(WAIT_MS)))
		return -ETIMEDOUT;
	++r->callbacks;
	if (dma_async_is_tx_complete(job.chan, work->cookie, NULL, NULL) != DMA_COMPLETE)
		return -EIO;
	++r->completed;
	r->held = false;
	r->submit_to_cb_ns += work->cb_ns - work->submitted;
	r->cb_after_return += work->cb_ns > work->returned;
	r->drain_ns += ktime_get_ns() - start;
	return 0;
}

/* One outstanding request. On uncertain submission, timeout or status
 * keep the live callback, mappings, channel and all buffers resident. */
static int one(struct xl_result *r, unsigned int stamp)
{
	struct xl_transfer *work = &job.work;
	int err;

	restore(r, stamp);
	if (job.chan) {
		err = submit(r, work);
		if (err)
			return err;
		err = drain(r, work);
		if (err)
			return err;
		unmap(r, work);
	} else {
		u64 t = ktime_get_ns();

		cpu_xor(&r->req);
		r->cpu_xor_ns += ktime_get_ns() - t;
		++r->completed;
	}
	return scan(r, stamp);
}

static int measure(struct xl_result *r)
{
	const struct xl_request *q = &r->req;
	unsigned int i;
	u64 cpu;
	int err = 0;

	r->voluntary = current->nvcsw;
	r->involuntary = current->nivcsw;
	cpu = writer_time();
	r->start = ktime_get_ns();
	for (i = 1; i <= q->reps; i += q->depth) {
		if (fatal_signal_pending(current)) {
			err = -EINTR;
			break;
		}
		if (ktime_get_ns() - r->start >= DEADLINE_NS) {
			err = -ETIME;
			break;
		}
		err = one(r, i);
		if (err)
			break;
		cond_resched();
	}
	r->end = ktime_get_ns();
	r->cpu = writer_time() - cpu;
	r->voluntary = current->nvcsw - r->voluntary;
	r->involuntary = current->nivcsw - r->involuntary;
	if (!err && r->end - r->start >= DEADLINE_NS)
		err = -ETIME;
	return err;
}

static int run(struct xl_result *r)
{
	struct xl_request *q = &r->req;
	unsigned int i, j;
	u64 t = ktime_get_ns();
	int err = 0;

	r->first_byte = -1;

#ifdef REVIVAL_XOR_CPU_FIXTURE
	if (q->mode)
		return -EOPNOTSUPP;
#endif
	if (q->mode) {
		struct dma_device *d;
		dma_cap_mask_t mask;

		dma_cap_zero(mask);
		dma_cap_set(DMA_MEMCPY, mask);
		dma_cap_set(DMA_XOR, mask);
		job.chan = dma_request_channel(mask, exact, (void *)&providers[q->mode]);
		if (!job.chan)
			return -EBUSY;
		r->matched = true;
		d = job.chan->device;
		if (d->copy_align || d->xor_align ||
		    q->size < 128 || q->size >= (16U << 20) ||
		    dma_max_mapping_size(d->dev) < q->stride ||
		    !is_dma_xor_aligned(d, q->src, q->dst, q->size)) {
			err = -EOPNOTSUPP;
			goto out;
		}
	}
	for (i = 0; i <= q->nsrc; ++i) {
		for (j = 0; j < q->chunks; ++j) {
			u8 *base = alloc_pages_exact(q->chunk, GFP_NOWAIT | __GFP_NOWARN);

			if (!base) {
				err = -ENOMEM;
				goto out;
			}
			job.area[i][j] = base;
			memset(base, POISON, q->chunk);
			cond_resched();
		}
	}
	err = pattern(q, false);
	if (err)
		goto out;
	r->setup_ns = ktime_get_ns() - t;
	err = measure(r);
	if (r->held)
		return err; /* Frozen forever, including all mappings. */
	if (!err) {
		t = ktime_get_ns();
		err = pattern(q, true);
		r->verify_ns = ktime_get_ns() - t;
		if (r->bad_reqs != (q->inject ? q->reps / 8 * 3 : 0) ||
		    r->bad_bytes != r->bad_reqs || r->checked != q->reps ||
		    r->restored != q->reps || r->scanned != q->size * q->reps)
			err = -EILSEQ;
	}
	r->verified = !err;
out:
	for (i = 0; i <= q->nsrc; ++i)
		for (j = 0; j < q->chunks; ++j)
			if (job.area[i][j])
				free_pages_exact(job.area[i][j], q->chunk);
	if (job.chan)
		dma_release_channel(job.chan);
	job.chan = NULL;
	memset(job.area, 0, sizeof(job.area));
	return err;
}

static bool allowed(void)
{
	return uid_eq(current_euid(), GLOBAL_ROOT_UID) && capable(CAP_SYS_ADMIN);
}

static ssize_t write_case(struct file *file, const char __user *data,
			  size_t n, loff_t *pos)
{
	char text[64];
	struct xl_request q = { 0 };
	unsigned int seq;
	int err;

	if (!allowed())
		return -EPERM;
	if (!n || n >= sizeof(text))
		return -EINVAL;
	if (copy_from_user(text, data, n))
		return -EFAULT;
	if (memchr(text, 0, n))
		return -EINVAL;
	text[n - (text[n - 1] == '\n')] = 0;
	if (!mutex_trylock(&lock))
		return -EBUSY;
	if (sealed) {
		err = -ESHUTDOWN;
		goto out;
	}
	if (!strcmp(text, "seal")) {
		sealed = true;
		err = 0;
		goto out;
	}
	err = parse(text, &q);
	if (err)
		goto out;
	seq = last.seq + 1;
	memset(&last, 0, sizeof(last));
	last.seq = seq;
	last.req = q;
	err = run(&last);
	last.error = err;
	if (err)
		sealed = true;
out:
	mutex_unlock(&lock);
	if (err)
		return err;
	return n;
}

static int show(struct seq_file *m, void *unused)
{
	const struct xl_result *r = &last;
	const struct xl_request *q = &r->req;
	const struct provider *p;

	if (!allowed())
		return -EPERM;
	if (!mutex_trylock(&lock))
		return -EBUSY;
	p = &providers[q->mode];
	seq_printf(m, "{\"schema\":\"xor-p-native-v1\",\"seq\":%u,\"sealed\":%s,"
		   "\"error\":%d,\"held\":%s,\"verified\":%s,"
		   "\"mode\":\"%s\",\"channel\":\"%s\",\"owner\":\"%s\","
		   "\"op\":\"%s\",\"size_B\":%u,\"reps\":%u,\"logical_B\":%u,"
		   "\"src_offset\":%u,\"dst_offset\":%u,\"pattern\":\"%s\","
		   "\"slots\":%u,\"stride_B\":%u,\"mapped_B\":%u,\"depth\":%u,"
		   "\"issued\":%u,\"callbacks\":%u,\"completed\":%u,"
		   "\"maps\":%u,\"unmaps\":%u,\"checked\":%u,"
		   "\"cb_after_return\":%u,"
		   "\"start_ns\":%llu,\"end_ns\":%llu,\"writer_ns\":%llu,"
		   "\"nvcsw\":%lu,\"nivcsw\":%lu,\"map_ns\":%llu,"
		   "\"prep_ns\":%llu,\"submit_to_cb_ns\":%llu,\"unmap_ns\":%llu,"
		   "\"submit_ns\":%llu,\"drain_ns\":%llu,",
		   r->seq, sealed ? "true" : "false", r->error,
		   r->held ? "true" : "false", r->verified ? "true" : "false",
		   r->seq ? p->mode : "idle", r->matched ? p->channel : "none",
		   r->matched ? p->owner : "none",
		   !r->seq ? "none" : q->inject ? "badp" : "checkp",
		   q->size, q->reps, q->size * r->checked,
		   q->src, q->dst, !r->seq ? "none" : "reuse8",
		   q->slots, q->stride, q->stride * r->maps, q->depth,
		   r->issued, r->callbacks, r->completed,
		   r->maps, r->unmaps, r->checked,
		   r->cb_after_return,
		   r->start, r->end, r->cpu, r->voluntary, r->involuntary,
		   r->map_ns, r->prep_ns, r->submit_to_cb_ns, r->unmap_ns,
		   r->submit_ns, r->drain_ns);
	seq_printf(m, "\"setup_ns\":%llu,\"restore_ns\":%llu,\"stamp_ns\":%llu,"
		   "\"cpu_xor_ns\":%llu,\"scan_ns\":%llu,\"verify_ns\":%llu,"
		   "\"restored_B\":%u,\"scanned_B\":%u,\"bad_reqs\":%u,"
		   "\"bad_bytes\":%u,\"first_req\":%u,\"first_byte\":%d}\n",
		   r->setup_ns, r->restore_ns, r->stamp_ns, r->cpu_xor_ns,
		   r->scan_ns, r->verify_ns, q->size * r->restored, r->scanned,
		   r->bad_reqs, r->bad_bytes, r->first_req, r->first_byte);
	mutex_unlock(&lock);
	return 0;
}

static int open_case(struct inode *inode, struct file *file)
{
	if (!allowed())
		return -EPERM;
	return single_open(file, show, NULL);
}

static const struct proc_ops ops = {
	.proc_open = open_case,
	.proc_read = seq_read,
	.proc_lseek = seq_lseek,
	.proc_release = single_release,
	.proc_write = write_case,
};

static int __init lab_init(void)
{
#ifndef REVIVAL_XOR_CPU_FIXTURE
	if (!IS_ENABLED(CONFIG_MACH_KIRKWOOD) || IS_ENABLED(CONFIG_ASYNC_TX_DMA))
		return -EOPNOTSUPP;
#endif
	if (!IS_ENABLED(CONFIG_ARM) || !IS_ENABLED(CONFIG_MV_XOR) ||
	    IS_ENABLED(CONFIG_CPU_BIG_ENDIAN) ||
	    PAGE_SIZE != 4096 || dma_get_cache_alignment() > GUARD ||
	    IS_ENABLED(CONFIG_MODULE_UNLOAD) || IS_ENABLED(CONFIG_SMP))
		return -EOPNOTSUPP;
	init_completion(&job.work.done);
	return proc_create("xor_p_native", 0600, NULL, &ops) ? 0 : -ENOMEM;
}
module_init(lab_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Single-core Kirkwood native CPU vs QD1 DMA parity check");
