/* SPDX-License-Identifier: GPL-2.0-or-later */
/* TS-419P+ lab. One reader, one measurement, native little endian. */
#include <linux/capability.h>
#include <linux/ktime.h>
#include <linux/major.h>
#include <linux/proc_fs.h>
#include <linux/sched.h>
#include <linux/uaccess.h>
#include <linux/workqueue.h>

struct rc01_header {
	u32 magic, abi, epoch, mode, pid, reason, count, lost;
	u64 begin, deadline, end, worker_birth;
};

struct rc01_group {
	u64 first, last, total, shortest, longest;
	u32 blocks, bytes, pages, partial, switched, over_ms;
};

static_assert(sizeof(struct rc01_header) == 64);
static_assert(sizeof(struct rc01_group) == 64);

static struct {
	struct rc01_header h;
	struct rc01_group groups[256];
} rc01;

static DEFINE_SPINLOCK(rc01_lock);
static DEFINE_MUTEX(rc01_control);
static atomic_t rc01_owned = ATOMIC_INIT(0);
static struct proc_dir_entry *rc01_proc;
static u32 rc01_serial, rc01_active;

/* Locked. Never hold the lock over a comparison. */
static void rc01_stop(u32 why, u64 now)
{
	if (!rc01_active)
		return;
	WRITE_ONCE(rc01_active, 0);
	rc01.h.end = min(now, rc01.h.deadline);
	rc01.h.reason = now >= rc01.h.deadline ? 2 : why;
}

static void rc01_expire(struct work_struct *work)
{
	spin_lock(&rc01_lock);
	rc01_stop(2, ktime_get_ns());
	spin_unlock(&rc01_lock);
}
static DECLARE_DELAYED_WORK(rc01_timeout, rc01_expire);

/* All fields fit even with 64 full 64 KiB operations. */
static noinline void rc01_push(u32 epoch, u64 first, u64 last,
			       unsigned long switches, struct r1bio *bio,
			       bool read_error, int j)
{
	struct rc01_header *h = &rc01.h;
	struct mddev *md = bio->mddev;
	struct rc01_group *g;
	u64 ns = last - first;
	u32 bytes;

	spin_lock(&rc01_lock);
	if (epoch != rc01_active)
		goto out;
	if (last >= h->deadline) {
		rc01_stop(2, last);
		goto out;
	}
	if (read_error || j >= 0 || first < h->begin || last < first ||
	    READ_ONCE(md->degraded) || READ_ONCE(md->raid_disks) != 2 ||
	    !test_bit(MD_RECOVERY_CHECK, &md->recovery) ||
	    bio->sectors <= 0 || bio->sectors > RESYNC_SECTORS ||
	    (h->pid && (h->pid != current->pid ||
			h->worker_birth != current->start_time))) {
		rc01_stop(read_error ? 3 : j >= 0 ? 4 : 5, last);
		goto out;
	}
	h->pid = current->pid;
	h->worker_birth = current->start_time;
	if (!h->count || rc01.groups[h->count - 1].blocks == 64) {
		if (h->count == ARRAY_SIZE(rc01.groups)) {
			h->lost = 1;
			rc01_stop(6, last);
			goto out;
		}
		g = &rc01.groups[h->count++];
		g->first = first;
		g->shortest = ns;
	} else {
		g = &rc01.groups[h->count - 1];
	}
	bytes = bio->sectors << 9;
	g->last = last;
	g->total += ns;
	g->shortest = min(g->shortest, ns);
	g->longest = max(g->longest, ns);
	g->blocks++;
	g->bytes += bytes;
	g->pages += DIV_ROUND_UP(bytes, PAGE_SIZE);
	g->partial += !!(bytes % PAGE_SIZE);
	g->switched += switches != current->nvcsw + current->nivcsw;
	g->over_ms += ns >= NSEC_PER_MSEC;
out:
	spin_unlock(&rc01_lock);
}

static int rc01_open(struct inode *i, struct file *f)
{
	if (!capable(CAP_SYS_ADMIN) || (f->f_flags & O_ACCMODE) != O_RDWR)
		return -EPERM;
	if (atomic_cmpxchg(&rc01_owned, 0, 1))
		return -EBUSY;
	return nonseekable_open(i, f);
}

static int rc01_release(struct inode *i, struct file *f)
{
	cancel_delayed_work_sync(&rc01_timeout);
	mutex_lock(&rc01_control);
	spin_lock(&rc01_lock);
	WRITE_ONCE(rc01_active, 0);
	spin_unlock(&rc01_lock);
	memset(&rc01, 0, sizeof(rc01));
	mutex_unlock(&rc01_control);
	atomic_set(&rc01_owned, 0);
	return 0;
}

static ssize_t rc01_write(struct file *f, const char __user *p,
			  size_t n, loff_t *off)
{
	char cmd;
	ssize_t ret = 1;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != 1)
		return -EINVAL;
	if (get_user(cmd, p))
		return -EFAULT;
	if (cmd < '0' || cmd > '2')
		return -EINVAL;
	mutex_lock(&rc01_control);
	if (cmd == '0') {
		spin_lock(&rc01_lock);
		if (!rc01.h.epoch)
			ret = -ENODATA;
		rc01_stop(1, ktime_get_ns());
		spin_unlock(&rc01_lock);
	} else if (rc01.h.epoch) {
		ret = -EBUSY;
	} else if (rc01_serial == (U32_MAX >> 1)) {
		ret = -EOVERFLOW;
	} else {
		spin_lock(&rc01_lock);
		rc01.h.magic = 0x31304352; /* RC01 */
		rc01.h.abi = 1;
		rc01.h.mode = cmd - '0';
		rc01.h.epoch = (++rc01_serial << 1) | (cmd == '2');
		rc01.h.begin = ktime_get_ns();
		rc01.h.deadline = rc01.h.begin + 12ULL * NSEC_PER_SEC;
		WRITE_ONCE(rc01_active, rc01.h.epoch);
		spin_unlock(&rc01_lock);
		schedule_delayed_work(&rc01_timeout, 12 * HZ + 1);
	}
	mutex_unlock(&rc01_control);
	return ret;
}

static ssize_t rc01_read(struct file *f, char __user *p, size_t n, loff_t *off)
{
	ssize_t ret;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	mutex_lock(&rc01_control);
	spin_lock(&rc01_lock);
	ret = rc01_active ? -EBUSY : rc01.h.epoch ? 0 : -ENODATA;
	spin_unlock(&rc01_lock);
	if (!ret)
		ret = simple_read_from_buffer(p, n, off, &rc01, 64 * (1 + rc01.h.count));
	mutex_unlock(&rc01_control);
	return ret;
}

static const struct proc_ops rc01_ops = {
	.proc_open = rc01_open, .proc_write = rc01_write,
	.proc_read = rc01_read, .proc_release = rc01_release,
};
