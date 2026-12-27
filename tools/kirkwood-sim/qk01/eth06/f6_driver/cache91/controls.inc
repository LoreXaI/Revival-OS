/* SPDX-License-Identifier: GPL-2.0-only */
static int c91_set(struct mv643xx_eth_private *mp, const char *s, size_t n)
{
	struct c91_bank *b = &mp->cache91;
	unsigned int mode, next;

	if ((n != 1 && (n != 2 || s[1] != '\n')) || s[0] < '0' || s[0] > '6')
		return -EINVAL;
	if (system_state != SYSTEM_RUNNING ||
	    mp->dev->reg_state != NETREG_REGISTERED)
		return -EBUSY;
	mode = s[0] - '0';
	if (mode == READ_ONCE(b->live))
		return 0;
	if (mode && READ_ONCE(b->live))
		return -EBUSY;
	if (mode) {
		next = b->generation + 1;
		memset(b, 0, sizeof(*b));
		b->generation = next;
		b->profile = READ_ONCE(mp->f6_mode);
		b->tx.mode = b->rx.mode = b->last = mode;
	}
	/* RTNL serializes control. No process runs concurrently with the
	 * serving softirq on UP. Publish live only after initialization. */
	barrier();
	WRITE_ONCE(b->live, mode);
	return 0;
}

static ssize_t f6_cache91_store(struct device *d, struct device_attribute *attr,
				const char *s, size_t n)
{
	int ret;

	if (!capable(CAP_NET_ADMIN))
		return -EPERM;
	if (!rtnl_trylock())
		return -EBUSY;
	ret = c91_set(netdev_priv(to_net_dev(d)), s, n);
	rtnl_unlock();
	if (ret)
		return ret;
	return n;
}

static ssize_t f6_cache91_show(struct device *d, struct device_attribute *attr,
			       char *buf)
{
	struct mv643xx_eth_private *mp = netdev_priv(to_net_dev(d));

	return sysfs_emit(buf, "%u\n", READ_ONCE(mp->cache91.live));
}

static int c91_extra(char *buf, int at, const char *tag, struct c91_turn *t)
{
	static const struct c91_time empty;
	static const struct c91_work idle;
	const struct c91_time *bins[] = {
		&t->plain, &t->special, &t->alloc, &t->drain, &t->boundary, &t->pair,
	};
	unsigned int i;
	int n = sysfs_emit_at(buf, at, "%s %llu %llu %llu %llu %llu %llu %llu "
			"%llu %llu %llu %llu\n", tag, t->pages, t->miss, t->first,
			t->roll, t->changed, t->small, t->emergency, t->tx_napi,
			t->tx_stock, t->tx_missing, t->tx_error);

	for (i = 0; i < ARRAY_SIZE(bins); ++i) {
		unsigned int mode = i < 2 ? 2 : (i < 5 ? 3 : 4);
		const struct c91_time *b = (mode == t->mode || (i == 5 && t->mode > 4))
					    ? bins[i] : &empty;

		n += sysfs_emit_at(buf, at + n, "%s-%u %llu %llu %llu %llu %llu %llu\n",
				   tag, i, b->count, b->total, b->low, b->high,
				   b->errors, b->zeros);
	}
	for (i = 0; i < ARRAY_SIZE(t->work); ++i) {
		const struct c91_work *w = t->mode == 2 ? &t->work[i] : &idle;

		n += sysfs_emit_at(buf, at + n, "%s-w%u %llu %llu %llu %llu\n",
				   tag, i, w->gets, w->puts, w->pages, w->consumed);
	}
	return n;
}

static ssize_t f6_cache91_stats_show(struct device *d, struct device_attribute *attr,
				     char *buf)
{
	struct net_device *dev = to_net_dev(d);
	struct mv643xx_eth_private *mp = netdev_priv(dev);
	struct c91_bank *b = &mp->cache91;
	int n = -EBUSY;

	if (!rtnl_trylock())
		return -EBUSY;
	if (dev->reg_state != NETREG_REGISTERED || READ_ONCE(b->live))
		goto out;
	if (!b->last) {
		n = -ENODATA;
		goto out;
	}
	n = sysfs_emit(buf, "cache91-v1 %d %u %u %u %u %lu %u\n",
		       dev->ifindex, b->profile, b->generation, b->last,
		       mp->t_clk, arm_delay_ops.ticks_per_jiffy, HZ);
	n += cache90_row(buf, n, "reclaim", &b->tx.base);
	n += cache90_row(buf, n, "refill", &b->rx.base);
	n += c91_extra(buf, n, "tx", &b->tx);
	n += c91_extra(buf, n, "rx", &b->rx);
out:
	rtnl_unlock();
	return n;
}

static DEVICE_ATTR(f6_cache91, 0600, f6_cache91_show, f6_cache91_store);
static DEVICE_ATTR(f6_cache91_stats, 0400, f6_cache91_stats_show, NULL);
