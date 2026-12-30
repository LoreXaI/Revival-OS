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
#include <linux/major.h>
#include <linux/netdevice.h>
#include <linux/rtnetlink.h>
#include <linux/blkdev.h>
static struct net_device *rx_port;
static atomic_t cb_seen, cb_eligible, cb_copied;

unsigned int revival_cb_mode(struct net_device *dev);
void revival_cb_count(struct net_device *dev, unsigned int mode,
		      unsigned int seen, unsigned int eligible, unsigned int copied);

unsigned int revival_cb_mode(struct net_device *dev)
{
	u32 mode = smp_load_acquire(&rx_profile);

	return (mode == 31 || mode == 32) && READ_ONCE(rx_port) == dev ?
		mode - 30 : 0;
}

void revival_cb_count(struct net_device *dev, unsigned int mode,
		      unsigned int seen, unsigned int eligible, unsigned int copied)
{
	atomic_add(seen, &cb_seen);
	atomic_add(eligible, &cb_eligible);
	atomic_add(copied, &cb_copied);
}

bool revival_rx_vector(void)
{
	u32 mode = READ_ONCE(rx_profile);

	return mode == 20 || mode == 23 || mode == 25;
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
	else {
		rx_owned = true;
		atomic_set(&cb_seen, 0);
		atomic_set(&cb_eligible, 0);
		atomic_set(&cb_copied, 0);
	}
	mutex_unlock(&rx_ctl);
	return ret ?: nonseekable_open(i, f);
}

/* Under RTNL the notifier retires a borrowed port before unregister.
 * Do not hold a netdev reference over the lifetime of a userspace fd.
 * The invalid state rejects reuse until close has drained the last poll.
 */
static int rx_event(struct notifier_block *nb, unsigned long event, void *info)
{
	struct net_device *dev = netdev_notifier_info_to_dev(info);

	if (event != NETDEV_UNREGISTER && event != NETDEV_GOING_DOWN &&
	    event != NETDEV_CHANGEMTU && event != NETDEV_CHANGENAME)
		return NOTIFY_DONE;
	spin_lock(&rxpage_lock);
	if (rx_port == dev) {
		WRITE_ONCE(rx_profile, U32_MAX);
		WRITE_ONCE(rx_port, NULL);
	}
	spin_unlock(&rxpage_lock);
	return NOTIFY_DONE;
}

static struct notifier_block rx_nb = { .notifier_call = rx_event };

static int rx_release(struct inode *i, struct file *f)
{
	struct file *pin;
	bool drain;

	mutex_lock(&rx_ctl);
	spin_lock(&rxpage_lock);
	drain = rx_profile >= 31;
	WRITE_ONCE(rx_profile, 0);
	WRITE_ONCE(rx_port, NULL);
	pin = rx_pin;
	rx_pin = NULL;
	spin_unlock(&rxpage_lock);
	if (drain)
		synchronize_net();
	wait_event(rx_wait, !atomic_read(&rx_active));
	if (pin)
		fput(pin);
	rx_owned = false;
	mutex_unlock(&rx_ctl);
	return 0;
}

struct rx_select {
	u32 mode, fd, major, minor;
	u8 uuid[16];
};

static bool rx_file_ok(struct file *pin, const struct rx_select *a)
{
	struct inode *inode = file_inode(pin);
	struct super_block *sb = inode->i_sb;
	static const u8 test_id[16] = {
		0x5a,0x72,0xd1,0x49,0xcc,0xea,0x40,0xf5,
		0x85,0xd5,0xf1,0x76,0xf4,0xe3,0xe5,0xaa
	};

	if (!(pin->f_mode & FMODE_READ) || (pin->f_mode & FMODE_WRITE) ||
	    !S_ISREG(inode->i_mode) || inode->i_nlink != 1)
		return false;
	if (sb->s_magic == TMPFS_MAGIC && shmem_mapping(pin->f_mapping) &&
	    !strcmp(sb->s_type->name, "tmpfs"))
		return a->mode != 25 && !a->major && !a->minor &&
			!memchr_inv(a->uuid, 0, sizeof(a->uuid));
	if (a->mode == 23 || sb->s_magic != EXT4_SUPER_MAGIC ||
	    strcmp(sb->s_type->name, "ext4") || !sb->s_bdev || sb_rdonly(sb) ||
	    sb->s_blocksize != PAGE_SIZE || sb->s_uuid_len != sizeof(test_id) ||
	    a->major != MD_MAJOR || MAJOR(sb->s_dev) != a->major ||
	    MINOR(sb->s_dev) != a->minor || memcmp(a->uuid, test_id, 16) ||
	    memcmp(sb->s_uuid.b, test_id, 16) || (inode->i_mode & 07777) != 0600 ||
	    uid_eq(inode->i_uid, GLOBAL_ROOT_UID) || i_size_read(inode) ||
	    mapping_mapped(pin->f_mapping))
		return false;
#if defined(CONFIG_ARCH_VERSATILE) && !defined(CONFIG_MACH_KIRKWOOD)
	return a->minor == 0;
#else
	return a->minor == 31;
#endif
}

static ssize_t rx_arm(struct file *f, const char __user *p, size_t n, loff_t *off)
{
	struct rx_select a;
	struct file *pin = NULL;
	struct net_device *port = NULL;
	ssize_t ret = n;

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	if (copy_from_user(&a, p, n))
		return -EFAULT;
	if (a.mode == 31 || a.mode == 32) {
		if (!a.fd || a.fd > INT_MAX || a.major || a.minor ||
		    memchr_inv(a.uuid, 0, sizeof(a.uuid)))
			return -EINVAL;
		rtnl_lock();
		port = __dev_get_by_index(&init_net, a.fd);
		if (!port || !port->dev.parent || !port->dev.parent->driver ||
		    strcmp(port->dev.parent->driver->name, "mv643xx_eth_port") ||
		    port->mtu != ETH_DATA_LEN || !netif_running(port) ||
		    !netif_device_present(port) || !netif_carrier_ok(port)) {
			rtnl_unlock();
			return -ENODEV;
		}
	} else {
		if (a.mode && a.mode != 20 && a.mode != 23 && a.mode != 25)
			return -EINVAL;
		pin = fget(a.fd);
		if (!pin)
			return -EBADF;
		if (!rx_file_ok(pin, &a)) {
			fput(pin);
			return -EINVAL;
		}
	}
	spin_lock(&rxpage_lock);
	if (rx_pin || rx_port || rx_profile)
		ret = -EBUSY;
	else {
		rx_pin = pin;
		WRITE_ONCE(rx_port, port);
		smp_store_release(&rx_profile, a.mode);
	}
	spin_unlock(&rxpage_lock);
	if (port)
		rtnl_unlock();
	if (ret < 0 && pin)
		fput(pin);
	return ret;
}

static ssize_t rx_state(struct file *f, char __user *p, size_t n, loff_t *off)
{
	u32 a[7] = { 0x52583032 };

	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (n != sizeof(a))
		return -EINVAL;
	spin_lock(&rxpage_lock);
	a[1] = rx_profile;
	a[2] = atomic_read(&rx_active);
	a[3] = rx_port ? rx_port->ifindex : 0;
	a[4] = atomic_read(&cb_seen);
	a[5] = atomic_read(&cb_eligible);
	a[6] = atomic_read(&cb_copied);
	spin_unlock(&rxpage_lock);
	return copy_to_user(p, a, n) ? -EFAULT : n;
}

static const struct proc_ops rx_ops = {
	.proc_open = rx_open, .proc_release = rx_release,
	.proc_read = rx_state, .proc_write = rx_arm,
};

static int __init rx_init(void)
{
	int err = register_netdevice_notifier(&rx_nb);

	if (err)
		return err;
	if (proc_create("revival_rx2", 0600, NULL, &rx_ops))
		return 0;
	unregister_netdevice_notifier(&rx_nb);
	return -ENOMEM;
}
late_initcall(rx_init);

bool shmem_rx_register(struct rxpage_offer *o)
{
	u32 mode = o->mode == 5 ? 25 : 23;
	bool ok;

	if (READ_ONCE(rx_profile) != mode)
		return false;
	spin_lock(&rxpage_lock);
	ok = rx_profile == mode && rx_pin && file_inode(rx_pin) == file_inode(o->file);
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
