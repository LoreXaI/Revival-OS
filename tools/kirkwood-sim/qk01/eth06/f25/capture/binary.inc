#ifdef CONFIG_MV643XX_ETH_F25
/* Binary export on frozen banks only. Never copy pointers, uninitialized
 * bytes or live state. One open file pins a generation through EOF. */
static const char * const f25_reasons[] = {
	NULL, "zero", "both", "tx", "refill", "budget", "write"
};

static int f25_encode(u8 *out, const struct t0_sample *s)
{
	u32 i;

	if (!s->reason)
		return -EIO;
	for (i = 1; i < ARRAY_SIZE(f25_reasons); i++)
		if (!strcmp(f25_reasons[i], s->reason))
			break;
	if (i == ARRAY_SIZE(f25_reasons))
		return -EIO;
	BUILD_BUG_ON(sizeof(*s) != 184 || offsetof(struct t0_sample, reason) != 92 ||
		     offsetof(struct t0_sample, cause) != 96 ||
		     offsetof(struct t0_sample, irq0) != 160);
	memcpy(out, s, 92);
	memcpy(out + 92, &i, 4);
	for (i = 0; i < 2; i++) {
		u8 *dst = out + 96 + 32*i;

		memcpy(dst, &s->cause[i], 28);
		memset(dst + 28, 0, 4);
	}
	memcpy(out + 160, (const u8 *)s + 160, 24);
	return 0;
}

static struct t0_sample *t0_at(struct t0_bank *b, unsigned int i)
{
	if (!b->large)
		return &b->slots[i];
	return &b->large[(i + (f25_wrap ? b->lost : 0)) & (b->capacity - 1)];
}

static int f25_open(struct inode *inode, struct file *file)
{
	unsigned long id = (unsigned long)pde_data(inode);
	int rc = -EBUSY;

	mutex_lock(&f25_lock);
	if (t0_stride || t0_pending || mv_f25_active ||
	    (id < 2 ? !t0_period || !t0_banks[id].target :
		      !f25_done || !f25_b[id-2].target))
		goto out;
	rc = nonseekable_open(inode, file);
	if (!rc) {
		file->private_data = (void *)id;
		f25_readers++;
	}
out:
	mutex_unlock(&f25_lock);
	return rc;
}

static int f25_release(struct inode *inode, struct file *file)
{
	mutex_lock(&f25_lock);
	f25_readers--;
	mutex_unlock(&f25_lock);
	return 0;
}

static ssize_t f25_read(struct file *file, char __user *dst, size_t count, loff_t *pos)
{
	unsigned long id = (unsigned long)file->private_data;
	struct t0_bank *p = &t0_banks[id & 1];
	struct f25_bank *b = &f25_b[id & 1];
	size_t width = id < 2 ? sizeof(struct t0_sample) : sizeof(struct f25_event);
	size_t saved = id < 2 ? p->used : min(b->seen, b->capacity);
	size_t i, n, first, skip;
	u8 *buf;
	ssize_t ret = -EIO;

	BUILD_BUG_ON(sizeof(struct f25_event) != 32);
	if (*pos < 0 || *pos > saved * width)
		return -EINVAL;
	if (!count || *pos == saved * width)
		return 0;
	first = (size_t)*pos / width;
	skip = (size_t)*pos % width;
	n = min_t(size_t, saved - first, PAGE_SIZE / width);
	buf = kmalloc(PAGE_SIZE, GFP_KERNEL);
	if (!buf)
		return -ENOMEM;
	for (i = 0; i < n; i++) {
		if (id < 2) {
			if (f25_encode(buf + i*width, t0_at(p, first + i)))
				goto out;
		} else {
			u32 off = f25_wrap ? b->seen - saved : 0;

			memcpy(buf + i*width, &b->data[(off + first + i) &
						       (b->capacity - 1)], width);
		}
	}
	ret = min(count, n*width - skip);
	if (copy_to_user(dst, buf + skip, ret))
		ret = -EFAULT;
	else
		*pos += ret;
out:
	kfree(buf);
	return ret;
}

static const struct proc_ops f25_file_ops = {
	.proc_open = f25_open,
	.proc_read = f25_read,
	.proc_release = f25_release,
};

static int __init f25_init(void)
{
	static const char * const names[] = { "poll0", "poll1", "events0", "events1" };
	struct proc_dir_entry *dir = proc_mkdir("mv_f25", NULL);
	unsigned long i;

	if (!dir)
		return -ENOMEM;
	for (i = 0; i < ARRAY_SIZE(names); i++)
		if (!proc_create_data(names[i], 0400, dir, &f25_file_ops, (void *)i)) {
			remove_proc_subtree("mv_f25", NULL);
			return -ENOMEM;
		}
	return 0;
}
late_initcall(f25_init);
#endif
