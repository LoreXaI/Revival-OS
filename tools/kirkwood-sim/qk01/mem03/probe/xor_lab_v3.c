// SPDX-License-Identifier: GPL-2.0-only
/* TS-419P+ lab only, Linux 6.12.119. One writer, bounded submission waves.
 * Insertion registers an idle endpoint. No unload on this target.
 */
#include <linux/module.h>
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
#define MAX_CHUNKS 64
#define MAX_DEPTH 8
#define DEADLINE_NS (10ULL * NSEC_PER_SEC)
#define WAIT_MS 500
#define POISON 0xa5
#define MAX_REQUESTS 4096
#define MAX_WORK (64U << 20)

static const struct provider {
	const char *mode, *channel, *owner;
} providers[] = {
	{ "cpu", "none", "none" },
	{ "dma0", "dma0chan0", "f1060800.xor" },
	{ "dma1", "dma1chan0", "f1060900.xor" },
};

struct xl_request {
	unsigned int mode, nsrc, size, reps, depth;
	unsigned int src, dst, slots, shift, stride, chunk, chunks;
	bool stream;
};

struct xl_result {
	struct xl_request req;
	unsigned int seq, issued, completed, maps, unmaps, callbacks, checked;
	unsigned int waves, peak_pending_at_return, early_waves;
	u64 start, end, cpu, map_ns, prep_ns, submit_to_cb_ns, unmap_ns;
	u64 submit_ns, drain_ns;
	unsigned long voluntary, involuntary;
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
	unsigned int mapped, slot, stamp;
	dma_addr_t addr[4];
};

/* Preserve the entire live wave on ambiguous submit or completion. */
static struct {
	struct dma_chan *chan;
	struct xl_transfer wave[MAX_DEPTH];
	u8 *area[4][MAX_CHUNKS]; /* independently contiguous chunks */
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

/* Only complete rotations. Slots are powers of two. Each chunk has
 * 2^shift slots. Never split one transfer into multiple descriptors.
 */
static int layout(struct xl_request *q)
{
	switch (q->size) {
	case 64:
		if (q->mode)
			return -EOPNOTSUPP;  /* mv_xor minimum 128 B */
		q->slots = 4096;
		q->shift = 8;
		break;
	case 1500:
		q->slots = 1024;
		q->shift = 5;
		break;
	case 4096:
		q->slots = 512;
		q->shift = 3;
		break;
	case 16384:
		q->slots = 128;
		q->shift = 1;
		break;
	case 65536:
		q->slots = 32;
		q->shift = 0;
		break;
	case 122880:
		q->slots = 16;
		q->shift = 0;
		break;
	case 262144:
		q->slots = 8;
		q->shift = 0;
		break;
	default:
		return -ERANGE;
	}
	if (!q->stream) {
		/* Keep the same working set across the depth sweep. */
		q->slots = MAX_DEPTH;
		q->shift = 0;
	}
	if (q->reps > MAX_REQUESTS || (u64)q->size * q->reps > MAX_WORK ||
	    (q->reps & (q->slots - 1)) || q->depth > q->slots)
		return -ERANGE;

	/* All four alignments have identical slot length and mapping extent.
	 * The guards and slack are never included in the descriptor length.
	 */
	q->stride = ALIGN(q->size + 2 * GUARD + 1, GUARD);
	q->chunk = q->stride << q->shift;
	q->chunks = q->slots >> q->shift;
	if (!q->chunks || q->chunks > MAX_CHUNKS ||
	    q->chunks * ALIGN(q->chunk, PAGE_SIZE) > (3U << 20))
		return -ERANGE;
	return 0;
}

static int parse(char *s, struct xl_request *q)
{
	char *mode = strsep(&s, " ");
	char *op = strsep(&s, " ");
	char *size = strsep(&s, " ");
	char *reps = strsep(&s, " ");
	char *offset = strsep(&s, " ");
	char *pattern = strsep(&s, " ");
	unsigned int i;

	if (!op || !s || !pattern || !offset || strlen(offset) != 2 ||
	    (offset[0] != '0' && offset[0] != '1') ||
	    (offset[1] != '0' && offset[1] != '1') ||
	    decimal(size, &q->size) || decimal(reps, &q->reps) ||
	    decimal(s, &q->depth) || !is_power_of_2(q->depth) ||
	    q->depth > MAX_DEPTH)
		return -EINVAL;
	q->src = offset[0] - '0';
	q->dst = offset[1] - '0';
	q->stream = !strcmp(pattern, "stream");
	if (!q->stream && strcmp(pattern, "reuse8"))
		return -EINVAL;
	q->nsrc = !strcmp(op, "copy") ? 1 : !strcmp(op, "xor3") ? 3 : 0;
	if (!q->nsrc)
		return -EINVAL;
	for (i = 0; i < ARRAY_SIZE(providers); ++i) {
		if (!strcmp(mode, providers[i].mode)) {
			q->mode = i;
			if ((!i && q->depth != 1) || (i && (q->src || q->dst)))
				return -EOPNOTSUPP;
			return layout(q);
		}
	}
	return -EINVAL;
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
	unsigned int i, offset = (slot & ((1U << q->shift) - 1)) * q->stride;

	for (i = 0; i <= q->nsrc; ++i) {
		job.cell[i] = job.area[i][slot >> q->shift] + offset;
		job.p[i] = job.cell[i] + GUARD + (i ? q->src : q->dst);
	}
}

/* Regenerate each source independently. Word loads and stores on odd
 * addresses must be legal on ARMv5, including the per-iteration stamps.
 */
static int pattern_slot(const struct xl_request *q, unsigned int slot, bool verify)
{
	u32 x[] = { 0, 0xe172c89b, 0x437aa236, 0xa6c7492d };
	unsigned int j, k;
	u32 final = q->reps - q->slots + slot + 1;

	for (j = 1; j <= q->nsrc; ++j)
		x[j] ^= slot << j;
	for (k = 0; k < q->size; k += 4) {
		u32 expected = 0;

		for (j = 1; j <= q->nsrc; ++j) {
			u32 v = x[j] = step(x[j]);

			if (verify && j == 1) {
				if (!k)
					v = final;
				if (k == q->size - 4)
					v = ~final;
			}
			if (verify) {
				if (get_unaligned_le32(job.p[j] + k) != v)
					return -EILSEQ;
			} else {
				put_unaligned_le32(v, job.p[j] + k);
			}
			expected ^= v;
		}
		if (verify && get_unaligned_le32(job.p[0] + k) != expected)
			return -EILSEQ;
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
	unsigned int n;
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
	}
	stamp = ktime_get_ns();
	r->map_ns += stamp - t;
	if (r->req.nsrc == 1)
		tx = dmaengine_prep_dma_memcpy(c, bus[0], bus[1], size, flags);
	else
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

static u32 output_word(unsigned int nsrc, unsigned int offset)
{
	u32 x = get_unaligned_le32(job.p[1] + offset);

	if (nsrc == 3)
		x ^= get_unaligned_le32(job.p[2] + offset) ^
		     get_unaligned_le32(job.p[3] + offset);
	return x;
}

/* Let ARMv5 use native word accesses only for known aligned operands. */
static __always_inline void xor_words(unsigned int size, bool src_odd, bool dst_odd)
{
	unsigned int i;

	for (i = 0; i < size; i += 4) {
		u32 x;

		if (src_odd)
			x = output_word(3, i);
		else
			x = *(u32 *)(job.p[1] + i) ^ *(u32 *)(job.p[2] + i) ^
			    *(u32 *)(job.p[3] + i);
		if (dst_odd)
			put_unaligned_le32(x, job.p[0] + i);
		else
			*(u32 *)(job.p[0] + i) = x;
	}
}

static void cpu_xor(const struct xl_request *q)
{
	if (q->src) {
		if (q->dst)
			xor_words(q->size, true, true);
		else
			xor_words(q->size, true, false);
	} else if (q->dst) {
		xor_words(q->size, false, true);
	} else {
		xor_words(q->size, false, false);
	}
}

static u64 writer_time(void)
{
	u64 u, s;

	task_cputime_adjusted(current, &u, &s);
	return u + s;
}

static int check_edges(struct xl_result *r, unsigned int stamp)
{
	unsigned int tail = r->req.size - 4;

	if (get_unaligned_le32(job.p[1]) != stamp ||
	    get_unaligned_le32(job.p[1] + tail) != ~stamp ||
	    get_unaligned_le32(job.p[0]) != output_word(r->req.nsrc, 0) ||
	    get_unaligned_le32(job.p[0] + tail) != output_word(r->req.nsrc, tail))
		return -EILSEQ;
	++r->checked;
	return 0;
}

static void stamp_slot(const struct xl_request *q, unsigned int stamp)
{
	select_slot(q, (stamp - 1) & (q->slots - 1));
	put_unaligned_le32(stamp, job.p[1]);
	put_unaligned_le32(~stamp, job.p[1] + q->size - 4);
}

static int drain(struct xl_result *r, unsigned int count)
{
	unsigned long deadline = jiffies + msecs_to_jiffies(WAIT_MS);
	unsigned int i, j;
	u64 start = ktime_get_ns();

	dma_async_issue_pending(job.chan);
	/* No buffer may be reused while any completion is still ambiguous. */
	r->held = true;
	for (i = 0; i < count; ++i) {
		struct xl_transfer *work = &job.wave[i];
		long remaining = deadline - jiffies;

		if (!wait_for_completion_timeout(&work->done, max(remaining, 0L)))
			return -ETIMEDOUT;
		++r->callbacks;
		if (dma_async_is_tx_complete(job.chan, work->cookie, NULL, NULL) != DMA_COMPLETE)
			return -EIO;
		++r->completed;
		r->submit_to_cb_ns += work->cb_ns - work->submitted;
	}
	r->held = false;
	r->drain_ns += ktime_get_ns() - start;
	for (i = 0; i < count; ++i) {
		unsigned int pending = 0;

		for (j = 0; j <= i; ++j)
			pending += job.wave[j].cb_ns > job.wave[i].returned;
		r->peak_pending_at_return = max(r->peak_pending_at_return, pending);
	}
	if (count > 1 && job.wave[0].cb_ns < job.wave[count - 1].submitted)
		++r->early_waves;
	return 0;
}

static int run_wave(struct xl_result *r, unsigned int first)
{
	unsigned int count, i;
	int err = 0, observed;

	for (count = 0; count < r->req.depth; ++count) {
		struct xl_transfer *work = &job.wave[count];

		work->stamp = first + count;
		work->slot = (work->stamp - 1) & (r->req.slots - 1);
		stamp_slot(&r->req, work->stamp);
		err = submit(r, work);
		if (err)
			break;
	}
	if (r->held || !count)
		return err;
	/* A local mapping/preparation failure still requires draining earlier submits. */
	observed = drain(r, count);
	if (observed)
		return observed;
	++r->waves;
	for (i = 0; i < count; ++i) {
		struct xl_transfer *work = &job.wave[i];

		unmap(r, work);
		select_slot(&r->req, work->slot);
		observed = check_edges(r, work->stamp);
		if (!err && observed)
			err = observed;
	}
	return err;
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
		if (job.chan) {
			err = run_wave(r, i);
		} else {
			stamp_slot(q, i);
			if (q->nsrc == 1)
				memcpy(job.p[0], job.p[1], q->size);
			else
				cpu_xor(q);
			++r->completed;
			err = check_edges(r, i);
		}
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
	int err = 0;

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
		    (q->nsrc == 1 ? !is_dma_copy_aligned(d, q->src, q->dst, q->size) :
				    !is_dma_xor_aligned(d, q->src, q->dst, q->size))) {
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
	err = measure(r);
	if (r->held)
		return err; /* Frozen forever, including all mappings. */
	if (!err)
		err = pattern(q, true);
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
	seq_printf(m, "{\"schema\":\"xor-lab-v3\",\"seq\":%u,\"sealed\":%s,"
		   "\"error\":%d,\"held\":%s,\"verified\":%s,"
		   "\"mode\":\"%s\",\"channel\":\"%s\",\"owner\":\"%s\","
		   "\"op\":\"%s\",\"size_B\":%u,\"reps\":%u,\"logical_B\":%u,"
		   "\"src_offset\":%u,\"dst_offset\":%u,\"pattern\":\"%s\","
		   "\"slots\":%u,\"stride_B\":%u,\"mapped_B\":%u,\"depth\":%u,"
		   "\"issued\":%u,\"callbacks\":%u,\"completed\":%u,"
		   "\"maps\":%u,\"unmaps\":%u,\"checked\":%u,"
		   "\"waves\":%u,\"peak_pending_at_return\":%u,\"early_waves\":%u,"
		   "\"start_ns\":%llu,\"end_ns\":%llu,\"writer_ns\":%llu,"
		   "\"nvcsw\":%lu,\"nivcsw\":%lu,\"map_ns\":%llu,"
		   "\"prep_ns\":%llu,\"submit_to_cb_ns\":%llu,\"unmap_ns\":%llu,"
		   "\"submit_ns\":%llu,\"drain_ns\":%llu}\n",
		   r->seq, sealed ? "true" : "false", r->error,
		   r->held ? "true" : "false", r->verified ? "true" : "false",
		   r->seq ? p->mode : "idle", r->matched ? p->channel : "none",
		   r->matched ? p->owner : "none",
		   !r->seq ? "none" : q->nsrc == 1 ? "copy" : "xor3",
		   q->size, q->reps, q->size * r->checked,
		   q->src, q->dst, !r->seq ? "none" : q->stream ? "stream" : "reuse8",
		   q->slots, q->stride, q->stride * r->maps, q->depth,
		   r->issued, r->callbacks, r->completed,
		   r->maps, r->unmaps, r->checked,
		   r->waves, r->peak_pending_at_return, r->early_waves,
		   r->start, r->end, r->cpu, r->voluntary, r->involuntary,
		   r->map_ns, r->prep_ns, r->submit_to_cb_ns, r->unmap_ns,
		   r->submit_ns, r->drain_ns);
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
	unsigned int i;

#ifndef REVIVAL_XOR_CPU_FIXTURE
	if (!IS_ENABLED(CONFIG_MACH_KIRKWOOD))
		return -EOPNOTSUPP;
#endif
	if (!IS_ENABLED(CONFIG_ARM) || !IS_ENABLED(CONFIG_MV_XOR) ||
	    IS_ENABLED(CONFIG_CPU_BIG_ENDIAN) ||
	    PAGE_SIZE != 4096 || dma_get_cache_alignment() > GUARD ||
	    IS_ENABLED(CONFIG_MODULE_UNLOAD) || IS_ENABLED(CONFIG_SMP))
		return -EOPNOTSUPP;
	for (i = 0; i < MAX_DEPTH; ++i)
		init_completion(&job.wave[i].done);
	return proc_create("xor_lab_v3", 0600, NULL, &ops) ? 0 : -ENOMEM;
}
module_init(lab_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Single-core Kirkwood DMAengine lab, synthetic buffers only");
