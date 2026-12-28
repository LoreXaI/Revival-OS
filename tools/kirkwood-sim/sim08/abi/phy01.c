// SPDX-License-Identifier: GPL-2.0
/* Private TS-419P+ lab only. One O_RDWR owner, one capture per open. */
#include <linux/capability.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/ktime.h>
#include <linux/mutex.h>
#include <linux/phy01.h>
#include <linux/proc_fs.h>
#include <linux/random.h>
#include <linux/sched.h>
#include <linux/siphash.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/vmalloc.h>
#include <linux/workqueue.h>

struct event01 {
	u64 ns;
	u32 pid;
	u16 group, event;
	u32 args[12];
};

struct header01 {
	u32 magic, abi, mask, port, capacity, count, lost, reason;
	u64 start, deadline, end, generation;
};

static_assert(sizeof(struct header01) == 64);
static_assert(sizeof(struct event01) == 64);

unsigned int phy01_mask, phy01_port;
EXPORT_SYMBOL_GPL(phy01_mask);
EXPORT_SYMBOL_GPL(phy01_port);
static hsiphash_key_t secret;
static DEFINE_RAW_SPINLOCK(events_lock);
static DEFINE_MUTEX(control_lock);
static atomic_t opened = ATOMIC_INIT(0);
static struct header01 *head;
static bool used;
static u64 generation;

u32 phy01_tag(const void *p)
{
	return hsiphash_1u32((u32)(unsigned long)p, &secret);
}
EXPORT_SYMBOL_GPL(phy01_tag);

static void finish_locked(u64 now)
{
	if (phy01_mask) {
		WRITE_ONCE(phy01_mask, 0);
		head->end = min(now, head->deadline);
		head->reason = now >= head->deadline ? 2 : 1;
	}
}

void phy01_put(unsigned int group, unsigned int event, const u32 *args)
{
	unsigned long flags;
	struct event01 *slot;
	u64 now;

	raw_spin_lock_irqsave(&events_lock, flags);
	if (!phy_on(group))
		goto done;
	now = ktime_get_ns();
	if (now >= head->deadline) {
		finish_locked(now);
		goto done;
	}
	if (head->count == head->capacity) {
		if (head->lost != U32_MAX)
			head->lost++;
		goto done;
	}
	slot = (struct event01 *)(head + 1) + head->count++;
	slot->ns = now;
	slot->pid = current->pid;
	slot->group = group;
	slot->event = event;
	memcpy(slot->args, args, sizeof(slot->args));
done:
	raw_spin_unlock_irqrestore(&events_lock, flags);
}
EXPORT_SYMBOL_GPL(phy01_put);

static void discard(void)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&events_lock, flags);
	finish_locked(ktime_get_ns());
	raw_spin_unlock_irqrestore(&events_lock, flags);
	vfree(head);
	head = NULL;
}

static void reap(struct work_struct *work)
{
	mutex_lock(&control_lock);
	discard();
	mutex_unlock(&control_lock);
}
static DECLARE_DELAYED_WORK(reaper, reap);

static void expire(struct work_struct *work)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&events_lock, flags);
	finish_locked(ktime_get_ns());
	raw_spin_unlock_irqrestore(&events_lock, flags);
}
static DECLARE_DELAYED_WORK(timeout01, expire);

static int acquire(struct inode *i, struct file *f)
{
	if (!capable(CAP_SYS_ADMIN) || (f->f_flags & O_ACCMODE) != O_RDWR)
		return -EPERM;
	if (atomic_cmpxchg(&opened, 0, 1))
		return -EBUSY;
	used = false;
	return nonseekable_open(i, f);
}

static int release01(struct inode *i, struct file *f)
{
	cancel_delayed_work_sync(&timeout01);
	cancel_delayed_work_sync(&reaper);
	mutex_lock(&control_lock);
	discard();
	mutex_unlock(&control_lock);
	atomic_set(&opened, 0);
	return 0;
}

/* ARM little endian. Start = mask, port, records, ms. Stop = four zeros. */
static ssize_t control(struct file *file, const char __user *src, size_t n, loff_t *pos)
{
	u32 a[4];
	unsigned long flags;
	ssize_t ret = n;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	if (copy_from_user(a, src, n))
		return -EFAULT;
	mutex_lock(&control_lock);
	if (!(a[0] | a[1] | a[2] | a[3])) {
		if (!head)
			ret = -ENODATA;
		else {
			raw_spin_lock_irqsave(&events_lock, flags);
			finish_locked(ktime_get_ns());
			raw_spin_unlock_irqrestore(&events_lock, flags);
		}
	} else if (used) {
		ret = -EBUSY;
	} else if (!a[0] || a[0] > 127 || a[1] > 65535 ||
		   (!!(a[0] & 12) != !!a[1]) || !a[2] || a[2] > 65535 ||
		   !a[3] || a[3] > 30000) {
		ret = -EINVAL;
	} else {
		head = vzalloc((1 + a[2]) * 64);
		if (!head) {
			ret = -ENOMEM;
			goto out;
		}
		used = true;
		*head = (struct header01){ 0x31305950, 1, a[0], a[1], a[2] };
		head->generation = ++generation;
		raw_spin_lock_irqsave(&events_lock, flags);
		head->start = ktime_get_ns();
		head->deadline = head->start + a[3] * 1000000ULL;
		WRITE_ONCE(phy01_port, a[1]);
		WRITE_ONCE(phy01_mask, a[0]);
		raw_spin_unlock_irqrestore(&events_lock, flags);
		schedule_delayed_work(&timeout01, msecs_to_jiffies(a[3]) + 1);
		schedule_delayed_work(&reaper, msecs_to_jiffies(a[3] + 30000));
	}
out:
	mutex_unlock(&control_lock);
	return ret;
}

static ssize_t download(struct file *f, char __user *buf, size_t n, loff_t *pos)
{
	unsigned long flags;
	ssize_t ret = -ENODATA;
	bool active;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	mutex_lock(&control_lock);
	if (head) {
		raw_spin_lock_irqsave(&events_lock, flags);
		active = phy01_mask != 0;
		raw_spin_unlock_irqrestore(&events_lock, flags);
		ret = active ? -EBUSY :
			simple_read_from_buffer(buf, n, pos, head, 64 * (1 + head->count));
	}
	mutex_unlock(&control_lock);
	return ret;
}

static const struct proc_ops operations = {
	.proc_open = acquire, .proc_write = control,
	.proc_read = download, .proc_release = release01,
};

static int __init register01(void)
{
	get_random_bytes(&secret, sizeof(secret));
	return proc_create("phy01", 0600, NULL, &operations) ? 0 : -ENOMEM;
}
late_initcall(register01);
