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

/* Built in with RX2R. Only the last close relinquishes custody. */
extern atomic_t revival_rxra_owner;
static DEFINE_MUTEX(v3_write_lock);
static DECLARE_WAIT_QUEUE_HEAD(v3_drain);
static atomic_t v3_active = ATOMIC_INIT(0);

enum { V3_GROW512 = 3 };
static DEFINE_SPINLOCK(v3_lock);
static struct file *v3_pin, *v3_reader;
static u32 v3_mode, v3_hits, v3_grants, v3_first, v3_breaks;
static u32 v3_conflicts, v3_other;
static pgoff_t v3_next, v3_begin;

static int v3_ra_open(struct inode *i, struct file *f)
{
	if (!capable(CAP_SYS_ADMIN) || (f->f_flags & O_ACCMODE) != O_RDWR)
		return -EPERM;
	if (atomic_cmpxchg_acquire(&revival_rxra_owner, 0, 1))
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
	atomic_set_release(&revival_rxra_owner, 0);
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
	if (a[0] != V3_GROW512)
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
	if (v3_pin && file_inode(v3_pin) != inode) {
		ret = -EBUSY;
	} else {
		if (!v3_pin) {
			v3_pin = pin;
			pin = NULL;
			v3_next = v3_begin = 0;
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
	u32 a[8];

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n < sizeof(a))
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
	spin_unlock(&v3_lock);
	return copy_to_user(p, a, sizeof(a)) ? -EFAULT : sizeof(a);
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
static noinline u32 v3_select(struct readahead_control *rac, bool expected,
			      unsigned long req)
{
	struct file_ra_state *ra = rac->ra;
	struct inode *inode = rac->mapping->host;
	pgoff_t idx = readahead_index(rac);
	u32 mode = 0;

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
		goto out;
	}
	if (!expected || req > 32 || ra->ra_pages != 32 ||
	    ra->size != 32 || ra->async_size != 32 ||
	    (rac->file->f_mode & FMODE_RANDOM) ||
	    i_size_read(inode) < SZ_32M ||
	    idx - ((u64)ra->prev_pos >> PAGE_SHIFT) > 32) {
		v3_breaks++;
		v3_next = 0;
		goto out;
	}
	if (!v3_reader)
		v3_reader = get_file(rac->file);
	if (!v3_next || idx != v3_next)
		v3_begin = idx;
	v3_next = idx + 32;
	if (idx >= v3_begin && idx - v3_begin >= 4096 &&
	    i_size_read(inode) >= ((loff_t)idx + 160) << PAGE_SHIFT) {
		if (!v3_grants++)
			v3_first = idx;
		v3_next = idx + 128;
		atomic_inc(&v3_active);
		mode = V3_GROW512;
	}
out:
	spin_unlock(&v3_lock);
	return mode;
}
