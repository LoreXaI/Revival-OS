/* Private laboratory gate. No production ABI. One arm per open.
 * Closing the owner blocks admission and drains synchronous offers.
 * Already padded receive fragments keep their own per-socket layout. */
#include <linux/proc_fs.h>
#include <linux/file.h>
#include <linux/magic.h>
static DEFINE_MUTEX(rx_ctl);
static struct file *rx_pin;
static bool rx_owned;
static u32 rx_profile;
static LIST_HEAD(rxpage_writes);
static DEFINE_SPINLOCK(rxpage_lock);
static DECLARE_WAIT_QUEUE_HEAD(rx_wait);
static atomic_t rx_active = ATOMIC_INIT(0);

bool revival_rx_vector(void)
{
	return READ_ONCE(rx_profile) != 0;
}
EXPORT_SYMBOL_GPL(revival_rx_vector);

static int rx_open(struct inode *i, struct file *f)
{
	int ret = 0;

	if (!capable(CAP_SYS_ADMIN) || (f->f_flags & O_ACCMODE) != O_RDWR)
		return -EPERM;
	mutex_lock(&rx_ctl);
	if (rx_owned)
		ret = -EBUSY;
	else
		rx_owned = true;
	mutex_unlock(&rx_ctl);
	return ret ?: nonseekable_open(i, f);
}

static int rx_release(struct inode *i, struct file *f)
{
	struct file *pin;

	mutex_lock(&rx_ctl);
	spin_lock(&rxpage_lock);
	WRITE_ONCE(rx_profile, 0);
	pin = rx_pin;
	rx_pin = NULL;
	spin_unlock(&rxpage_lock);
	wait_event(rx_wait, !atomic_read(&rx_active));
	if (pin)
		fput(pin);
	rx_owned = false;
	mutex_unlock(&rx_ctl);
	return 0;
}

static ssize_t rx_arm(struct file *f, const char __user *p, size_t n, loff_t *off)
{
	u32 a[2];
	struct file *pin;
	ssize_t ret = n;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	if (copy_from_user(a, p, n))
		return -EFAULT;
	if (a[0] != 20 && a[0] != 23)
		return -EINVAL;
	pin = fget(a[1]);
	if (!pin)
		return -EBADF;
	if (!(pin->f_mode & FMODE_READ) || (pin->f_mode & FMODE_WRITE) ||
	    !S_ISREG(file_inode(pin)->i_mode) ||
	    file_inode(pin)->i_sb->s_magic != TMPFS_MAGIC ||
	    !shmem_mapping(pin->f_mapping) ||
	    strcmp(file_inode(pin)->i_sb->s_type->name, "tmpfs")) {
		fput(pin);
		return -EINVAL;
	}
	spin_lock(&rxpage_lock);
	if (rx_pin)
		ret = -EBUSY;
	else {
		rx_pin = pin;
		WRITE_ONCE(rx_profile, a[0]);
	}
	spin_unlock(&rxpage_lock);
	if (ret < 0)
		fput(pin);
	return ret;
}

static ssize_t rx_state(struct file *f, char __user *p, size_t n, loff_t *off)
{
	u32 a[3] = { 0x52583031 };

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	spin_lock(&rxpage_lock);
	a[1] = rx_profile;
	a[2] = atomic_read(&rx_active);
	spin_unlock(&rxpage_lock);
	return copy_to_user(p, a, n) ? -EFAULT : n;
}

static const struct proc_ops rx_ops = {
	.proc_open = rx_open, .proc_release = rx_release,
	.proc_read = rx_state, .proc_write = rx_arm,
};

static int __init rx_init(void)
{
	return proc_create("revival_rx", 0600, NULL, &rx_ops) ? 0 : -ENOMEM;
}
late_initcall(rx_init);

bool shmem_rx_register(struct rxpage_offer *o)
{
	bool ok;

	if (READ_ONCE(rx_profile) != 23)
		return false;
	spin_lock(&rxpage_lock);
	ok = rx_profile == 23 && rx_pin && file_inode(rx_pin) == file_inode(o->file);
	if (ok) {
		list_add(&o->link, &rxpage_writes);
		atomic_inc(&rx_active);
	}
	spin_unlock(&rxpage_lock);
	return ok;
}
EXPORT_SYMBOL_GPL(shmem_rx_register);

void shmem_rx_withdraw(struct rxpage_offer *o)
{
	spin_lock(&rxpage_lock);
	list_del(&o->link);
	spin_unlock(&rxpage_lock);
	if (atomic_dec_and_test(&rx_active))
		wake_up_all(&rx_wait);
}
EXPORT_SYMBOL_GPL(shmem_rx_withdraw);
