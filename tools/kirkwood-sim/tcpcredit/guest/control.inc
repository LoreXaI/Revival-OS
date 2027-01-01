
/* Only inside the isolated single-CPU fixture. Snapshot between doses. */
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
u32 revival_tc_stats[7];
u32 revival_rpc[12];
#ifdef TCP_CREDIT_TRACE
EXPORT_SYMBOL_GPL(revival_rpc);
#endif
static int credit_show(struct seq_file *m, void *unused)
{
	int i;
	seq_printf(m, "TRACE %u %u", revival_tc_mode, revival_tc_profile);
	for (i = 0; i < 7; i++)
		seq_printf(m, " %u", revival_tc_stats[i]);
	for (i = 0; i < 11; i++)
		seq_printf(m, " %u", revival_rpc[i]);
	seq_putc(m, '\n');
	return 0;
}
static int credit_open(struct inode *i, struct file *f)
{
	return single_open(f, credit_show, NULL);
}
static ssize_t credit_write(struct file *f, const char __user *p, size_t n, loff_t *off)
{
	char cmd[40];
	unsigned int mode, profile;
	if (n >= sizeof(cmd) || copy_from_user(cmd, p, n))
		return -EINVAL;
	cmd[n] = 0;
	if (sscanf(cmd, "%u %u", &mode, &profile) != 2)
		return -EINVAL;
	revival_tc_set(mode, profile);
	return n;
}
static const struct proc_ops credit_ops = {
	.proc_open = credit_open,
	.proc_read = seq_read,
	.proc_write = credit_write,
	.proc_release = single_release,
};
static int __init credit_init(void)
{
	return proc_create("lab_credit", 0600, NULL, &credit_ops) ? 0 : -ENOMEM;
}
late_initcall(credit_init);
