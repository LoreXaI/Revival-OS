/* Private DIAG v3. Binary control scoped to one pinned regular file. */
#include <linux/capability.h>
#include <linux/init.h>
#include <linux/major.h>
#include <linux/sizes.h>
#include <linux/magic.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>

#include <linux/file.h>
#include <linux/mutex.h>

static atomic_t v3_owner = ATOMIC_INIT(0);
static DEFINE_MUTEX(v3_write_lock);
static DECLARE_WAIT_QUEUE_HEAD(v3_drain);
static atomic_t v3_active = ATOMIC_INIT(0);

enum { V3_GROW1024 = 1, V3_GROW512 = 3, V3_ADAPTIVE = 4 };
static DEFINE_SPINLOCK(v3_lock);
static struct file *v3_pin, *v3_reader;
static u32 v3_mode, v3_hits, v3_grants, v3_first, v3_breaks;
static u32 v3_conflicts, v3_other;
static pgoff_t v3_next, v3_begin;

static struct {
	u32 last, small, resumes, gaps, low, busy, md, limit;
	u32 sync, unexpected, rejected, maxgap;
} v3_stat;

@ADAPTIVE@

static int v3_ra_open(struct inode *i, struct file *f)
{
	if (!capable(CAP_SYS_ADMIN) || (f->f_flags & O_ACCMODE) != O_RDWR)
		return -EPERM;
	if (atomic_cmpxchg_acquire(&v3_owner, 0, 1))
		return -EBUSY;
	return nonseekable_open(i, f);
}

static void v3_stop(void)
{
	struct file *pin, *reader;

	spin_lock(&v3_lock);
	WRITE_ONCE(v3_mode, 0);
	pin = v3_pin;
	reader = v3_reader;
	v3_pin = v3_reader = NULL;
	spin_unlock(&v3_lock);
	/* Wait for admitted growth submissions, not disk completion. */
	wait_event(v3_drain, !atomic_read(&v3_active));
	if (reader)
		fput(reader);
	if (pin)
		fput(pin);
}

static int v3_ra_close(struct inode *i, struct file *f)
{
	v3_stop();
	atomic_set_release(&v3_owner, 0);
	return 0;
}

static ssize_t v3_ra_update(struct file *f, const char __user *p,
			   size_t n, loff_t *off)
{
	u32 a[2];
	struct file *pin;
	struct inode *inode;
	ssize_t ret = n;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	if (copy_from_user(a, p, n))
		return -EFAULT;
	if (!a[0] && !a[1]) {
		v3_stop();
		return n;
	}
#ifdef REVIVAL_ADAPTIVE
	if (a[0] == 128 || a[0] == 256 || a[0] == 512) {
		bool drain = false;

		if (a[1])
			return -EINVAL;
		spin_lock(&v3_lock);
		if (v3_mode != V3_ADAPTIVE)
			ret = -EINVAL;
		else {
			drain = a[0] < v3_stat.limit;
			v3_fence = drain;
			v3_stat.limit = a[0];
			if (a[0] == 128)
				v3_cold();
		}
		spin_unlock(&v3_lock);
		/* Fence submissions accepted under the previous ceiling. */
		if (drain) {
			wait_event(v3_drain, !atomic_read(&v3_active));
			spin_lock(&v3_lock);
			v3_fence = false;
			spin_unlock(&v3_lock);
		}
		return ret;
	}
	if (a[0] != V3_ADAPTIVE && a[0] != V3_GROW1024 && a[0] != V3_GROW512)
#else
	if (a[0] != V3_GROW1024 && a[0] != V3_GROW512)
#endif
		return -EINVAL;
	pin = fget(a[1]);
	if (!pin)
		return -EBADF;
	inode = file_inode(pin);
	if (!(pin->f_mode & FMODE_READ) || (pin->f_mode & FMODE_WRITE) ||
	    !S_ISREG(inode->i_mode) || inode->i_sb->s_magic != EXT4_SUPER_MAGIC ||
	    inode->i_sb->s_dev != MKDEV(MD_MAJOR, 0) ||
	    strcmp(inode->i_sb->s_type->name, "ext4") ||
	    mapping_min_folio_order(inode->i_mapping) ||
	    READ_ONCE(inode_to_bdi(inode)->ra_pages) != 32) {
		fput(pin);
		return -EINVAL;
	}
	spin_lock(&v3_lock);
	if (v3_pin && (file_inode(v3_pin) != inode || v3_mode != a[0])) {
		ret = -EBUSY;
	} else {
		if (!v3_pin) {
			v3_pin = pin;
			pin = NULL;
			v3_next = v3_begin = 0;
			memset(&v3_stat, 0, sizeof(v3_stat));
#ifdef REVIVAL_ADAPTIVE
			v3_cold();
			v3_until = v3_last_tick = jiffies;
			v3_last_idx = 0;
			v3_stat.limit = 512;
#endif
			v3_conflicts = v3_other = 0;
			v3_hits = v3_grants = v3_first = v3_breaks = 0;
		}
		WRITE_ONCE(v3_mode, a[0]);
	}
	spin_unlock(&v3_lock);
	if (pin)
		fput(pin);
	return ret;
}

static ssize_t v3_ra_write(struct file *f, const char __user *p,
			   size_t n, loff_t *off)
{
	ssize_t ret;

	mutex_lock(&v3_write_lock);
	ret = v3_ra_update(f, p, n, off);
	mutex_unlock(&v3_write_lock);
	return ret;
}

static ssize_t v3_ra_read(struct file *f, char __user *p, size_t n, loff_t *off)
{
	u32 a[20];
	size_t len = n >= sizeof(a) ? sizeof(a) : 8 * sizeof(u32);

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n < len)
		return -EINVAL;
	spin_lock(&v3_lock);
	a[0] = 3;
	a[1] = v3_mode;
	a[2] = v3_hits;
	a[3] = v3_grants;
	a[4] = v3_first;
	a[5] = v3_breaks;
	a[6] = v3_conflicts;
	a[7] = v3_other;
	static_assert(sizeof(v3_stat) == 12 * sizeof(u32));
	memcpy(a + 8, &v3_stat, sizeof(v3_stat));
	spin_unlock(&v3_lock);
	return copy_to_user(p, a, len) ? -EFAULT : (ssize_t)len;
}

static const struct proc_ops v3_ra_ops = {
	.proc_open = v3_ra_open, .proc_release = v3_ra_close,
	.proc_read = v3_ra_read, .proc_write = v3_ra_write,
};

static int __init v3_ra_register(void)
{
	static_assert(PAGE_SIZE == 4096);
	return proc_create("revival_ra", 0600, NULL, &v3_ra_ops) ? 0 : -ENOMEM;
}
late_initcall(v3_ra_register);

/* No shared-cache inference. Track adjacent *expected* marker hits on a
 * single pinned open file description, not every byte or every RPC. */
static noinline u32 v3_select(struct readahead_control *rac, bool async, bool expected,
			      unsigned long req)
{
	struct file_ra_state *ra = rac->ra;
	struct inode *inode = rac->mapping->host;
	pgoff_t idx = readahead_index(rac);
	u32 step = 0;
	bool valid;

	if (!rac->file || ra != &rac->file->f_ra)
		return 0;
	spin_lock(&v3_lock);
	if (!v3_pin || file_inode(v3_pin) != inode)
		goto out;
	v3_hits++;
	if (v3_conflicts || READ_ONCE(inode_to_bdi(inode)->ra_pages) != 32) {
		v3_conflicts = 1;
		goto out;
	}
	if (v3_reader && v3_reader != rac->file) {
		v3_other++;
#ifdef REVIVAL_ADAPTIVE
		if (v3_mode == V3_ADAPTIVE) {
			v3_until = jiffies + HZ;
			v3_cold();
		}
#endif
		goto out;
	}
	valid = expected && req <= 32 && ra->ra_pages == 32 &&
		ra->size == 32 && ra->async_size == 32 &&
		!(rac->file->f_mode & FMODE_RANDOM) &&
		i_size_read(inode) >= SZ_32M &&
		idx - ((u64)ra->prev_pos >> PAGE_SHIFT) <= 32;
#ifdef REVIVAL_ADAPTIVE
	if (v3_mode == V3_ADAPTIVE &&
	    (v3_fence || (rac->file->f_mode & (FMODE_NOREUSE | FMODE_WRITE)))) {
		v3_cold();
		goto out;
	}
#endif
	if (!valid) {
		v3_breaks++;
		if (!async)
			v3_stat.sync++;
		else if (!expected)
			v3_stat.unexpected++;
		else
			v3_stat.rejected++;
	} else {
		if (!v3_reader)
			v3_reader = get_file(rac->file);
		if (v3_next && idx != v3_next)
			v3_stat.gaps++;
	}
#ifdef REVIVAL_ADAPTIVE
	if (v3_mode == V3_ADAPTIVE) {
		step = v3_adapt(inode, idx, valid,
				ra->ra_pages != 32 || (rac->file->f_mode & FMODE_RANDOM));
		goto done;
	}
#endif
	if (!valid) {
		v3_next = 0;
		goto out;
	}
	if (!v3_next || idx != v3_next)
		v3_begin = idx;
	v3_next = idx + 32;
	step = v3_mode == V3_GROW512 ? 128 : 256;
	if (idx < v3_begin || idx - v3_begin < 4096 ||
	    i_size_read(inode) < ((loff_t)idx + 32 + step) << PAGE_SHIFT)
		step = 0;
#ifdef REVIVAL_ADAPTIVE
done:
#endif
	if (step) {
		if (!v3_grants++)
			v3_first = idx;
		else if (idx > v3_stat.last)
			v3_stat.maxgap = max_t(u32, v3_stat.maxgap, idx - v3_stat.last);
		v3_stat.last = idx;
		v3_next = idx + step;
		atomic_inc(&v3_active);
	}
out:
	spin_unlock(&v3_lock);
	return step;
}
