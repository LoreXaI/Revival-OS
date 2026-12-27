static ssize_t f6_mode_show(struct device *d, struct device_attribute *attr,
			    char *buf)
{
	struct mv643xx_eth_private *mp = netdev_priv(to_net_dev(d));
	unsigned int mode = READ_ONCE(mp->f6_mode);

	return sysfs_emit(buf, "%u%u%u\n", !!(mode & F6_ARM),
			  !!(mode & F6_RX), !!(mode & F6_TX));
}

static ssize_t f6_mode_store(struct device *d, struct device_attribute *attr,
			     const char *buf, size_t count)
{
	int ret;

	if (!capable(CAP_NET_ADMIN))
		return -EPERM;
	/* Do not block unregister_netdev() waiting for active sysfs users. */
	if (!rtnl_trylock())
		return -EBUSY;
	ret = f6_set(netdev_priv(to_net_dev(d)), buf, count);
	rtnl_unlock();
	if (ret)
		return ret;
	return count;
}

static ssize_t f6_stats_show(struct device *d, struct device_attribute *attr,
			     char *buf)
{
	struct net_device *dev = to_net_dev(d);
	struct mv643xx_eth_private *mp = netdev_priv(dev);
	int i, ret = -EBUSY;

	if (!rtnl_trylock())
		return -EBUSY;
	mutex_lock(&f25_lock);
	if (dev->reg_state != NETREG_REGISTERED || !t0_period ||
	    t0_stride || t0_pending || mv_f25_active)
		goto out;
	ret = -ENODATA;
	for (i = 0; i < ARRAY_SIZE(t0_banks); ++i) {
		const struct t0_bank *b = &t0_banks[i];

		if (b->target != dev->ifindex)
			continue;
		ret = sysfs_emit(buf, "f6-v1 %d %u %llu %llu %llu %llu\n",
				 b->target, READ_ONCE(mp->f6_mode),
				 b->f6.r1_calls, b->f6.r1_ok,
				 b->f6.tx_calls, b->f6.suppressed);
		break;
	}
out:
	mutex_unlock(&f25_lock);
	rtnl_unlock();
	return ret;
}

static DEVICE_ATTR(f6_mode, 0600, f6_mode_show, f6_mode_store);
static DEVICE_ATTR(f6_stats, 0400, f6_stats_show, NULL);
static struct attribute *f6_attrs[] = {
	&dev_attr_f6_mode.attr,
	&dev_attr_f6_stats.attr,
	NULL,
};
static const struct attribute_group f6_group = { .attrs = f6_attrs };
