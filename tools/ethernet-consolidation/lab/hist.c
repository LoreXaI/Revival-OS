/* Lab only. One fixed ifindex in init_net. One row per successful refill count. */
#if defined(CONFIG_SMP) || defined(CONFIG_NETPOLL) || !defined(CONFIG_PREEMPT_NONE)
#error "refill histogram requires UP PREEMPT_NONE without NETPOLL"
#endif
struct refill_bin {
	u64 calls, open, full, fallback, alloc_fail, map_fail, attempts, full_napi;
};

static struct refill_bin bins[18];
static int refill_target;
static DEFINE_SPINLOCK(refill_lock);

static void count_refill(int ifindex, int n, int budget, int fallback, int error)
{
	struct refill_bin *b = &bins[n > 16 ? 17 : n];

	spin_lock_bh(&refill_lock);
	if (refill_target > 0 && refill_target == ifindex) {
		b->calls++;
		b->open += budget == INT_MAX;
		b->full += n == budget;
		b->fallback += fallback;
		b->alloc_fail += error == 1;
		b->map_fail += error == 2;
		b->attempts += n + !!error;
		b->full_napi += n > 0 && n == budget && !fallback && !error;
	}
	spin_unlock_bh(&refill_lock);
}

static int refill_select(const char *val, const struct kernel_param *kp)
{
	int n;

	if (kstrtoint(val, 10, &n) || n < 0)
		return -EINVAL;
	spin_lock_bh(&refill_lock);
	if (n > 0 && refill_target) {
		spin_unlock_bh(&refill_lock);
		return -EBUSY;
	}
	if (n)
		memset(bins, 0, sizeof(bins));
	refill_target = n;
	spin_unlock_bh(&refill_lock);
	return 0;
}

static int refill_read(char *buf, const struct kernel_param *kp)
{
	static struct refill_bin snapshot[18];
	int i, len = 0;

	spin_lock_bh(&refill_lock);
	if (refill_target) {
		spin_unlock_bh(&refill_lock);
		return -EBUSY;
	}
	memcpy(snapshot, bins, sizeof(snapshot));
	spin_unlock_bh(&refill_lock);
	for (i = 0; i < ARRAY_SIZE(snapshot); i++) {
		const struct refill_bin *b = snapshot + i;

		len += scnprintf(buf + len, PAGE_SIZE - len,
				 "%d %llu %llu %llu %llu %llu %llu %llu %llu\n",
				 i, b->calls, b->open, b->full, b->fallback,
				 b->alloc_fail, b->map_fail, b->attempts, b->full_napi);
	}
	return len;
}

static const struct kernel_param_ops refill_ops = {
	.set = refill_select,
	.get = refill_read,
};
module_param_cb(refill_hist, &refill_ops, NULL, 0600);
