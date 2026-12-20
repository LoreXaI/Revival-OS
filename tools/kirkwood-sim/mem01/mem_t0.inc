/* SPDX-License-Identifier: GPL-2.0-only */
/* Single CPU LCD lab, one stable interface/queue. No pointers leave this module. */
#ifdef CONFIG_MV643XX_ETH_MEM_T0
#if defined(CONFIG_SMP) || defined(CONFIG_NETPOLL) || !defined(CONFIG_MV643XX_ETH_T0)
#error MEM_T0 requires UP, T0 and no netpoll
#endif
#include <linux/kernel_stat.h>
#include <linux/hash.h>
struct mt_slot {
	const struct page *key;
	u64 id, delivered, returned, ready;
	u32 status, generation;
};
static struct mt_slot mt_slots[256];
static int mt_hash[512];
static unsigned int mt_state, mt_epoch, mt_stride, mt_skip, mt_used;
static unsigned int mt_offset;
static int mt_ifindex, mt_target;
static u64 mt_start, mt_stop, mt_seen, mt_lost, mt_puts, mt_ready;
static int mt_left, mt_right;
module_param_named(mt_ifindex, mt_ifindex, int, 0600);
module_param_named(mt_offset, mt_offset, uint, 0600);

static int mt_snapshot(struct mv643xx_eth_private *mp)
{
#ifdef MT_POOL
	struct rx_queue *q = &mp->rxq[0];
	struct page_pool *p = q->pool;
	int count;

	if (!p || mp->rxq_count != 1)
		return -1;
	count = p->ring.producer - p->ring.consumer_head;
	if (count < 0 || (!count && !__ptr_ring_empty(&p->ring)))
		count += p->ring.size;
	return (int)(p->pages_state_hold_cnt -
		(u32)atomic_read(&p->pages_state_release_cnt)) -
		(int)p->alloc.count - count - q->rx_desc_count;
#else
	return -1;
#endif
}

/* State changes at poll boundaries keep the snapshot out of incomplete batches. */
static void mt_boundary(struct mv643xx_eth_private *mp)
{
	unsigned int state = READ_ONCE(mt_state);

	if ((state != 1 && state != 3) || mp->dev->ifindex != mt_target)
		return;
	if (state == 1) {
		mt_left = mt_snapshot(mp);
		mt_start = ktime_get_ns();
		WRITE_ONCE(mt_state, 2);
	} else {
		mt_stop = ktime_get_ns();
		mt_right = mt_snapshot(mp);
		WRITE_ONCE(mt_state, 0);
	}
}

static void mt_deliver(struct mv643xx_eth_private *mp, const struct page *p)
{
	struct mt_slot *s;
	unsigned int h;

	if ((READ_ONCE(mt_state) != 2 && READ_ONCE(mt_state) != 3) ||
	    mp->dev->ifindex != mt_target)
		return;
	mt_seen++;
	if (mt_skip) {
		mt_skip--;
		return;
	}
	mt_skip = mt_stride - 1;
	h = hash_ptr(p, 9);
	if (mt_used >= ARRAY_SIZE(mt_slots) || (p && mt_hash[h])) {
		mt_lost++;
		return;
	}
	s = &mt_slots[mt_used++];
	if (p)
		mt_hash[h] = mt_used;
	s->key = p;
	s->id = mt_seen;
	s->generation = mt_epoch;
	s->status = p ? 0 : 5;
	s->ready = s->returned = 0;
	s->delivered = ktime_get_ns();
}

#ifdef MT_POOL
void mv_mem01_return(const struct page_pool *, const struct page *, unsigned int);
void mv_mem01_return(const struct page_pool *pool, const struct page *p, unsigned int phase)
{
	struct mt_slot *s;
	unsigned int h, idx;
	bool protect;
	unsigned int state = READ_ONCE(mt_state);

	if ((state != 2 && state != 3) || !p)
		return;
	protect = !irqs_disabled() && !in_softirq();
	if (protect)
		local_bh_disable();
	h = hash_ptr(p, 9);
	idx = mt_hash[h];
	if (!idx || mt_slots[idx-1].key != p)
		goto done;
	s = &mt_slots[idx-1];
	if (phase == 1) {
		mt_puts++;
		s->returned = ktime_get_ns();
	} else {
		if (phase == 2 || phase == 3) {
			mt_ready++;
			s->ready = ktime_get_ns();
		}
		s->key = NULL;
		mt_hash[h] = 0;
	}
	s->status = phase;
done:
	if (protect)
		local_bh_enable();
}
#endif

static int mt_set(const char *val, const struct kernel_param *kp)
{
	int n, err = kstrtoint(val, 10, &n);

	if (err)
		return err;
	if (n < -1 || (n > 0 && mt_ifindex <= 0))
		return -EINVAL;
	if (n > 0 && mt_state)
		return -EBUSY;
	if (n > 0) {
		memset(mt_hash, 0, sizeof(mt_hash));
		mt_target = mt_ifindex;
		mt_stride = n;
		mt_start = mt_stop = mt_seen = mt_lost = mt_puts = mt_ready = 0;
		mt_left = mt_right = -1;
		mt_skip = mt_offset = mt_used = 0;
		mt_epoch++;
		WRITE_ONCE(mt_state, 1);
	} else if (n == 0 && mt_state == 2) {
		WRITE_ONCE(mt_state, 3);
	} else if (n == -1) {
		WRITE_ONCE(mt_state, 0);
		mt_stop = ktime_get_ns();
		mt_right = -1;
	} else {
		return -EINVAL;
	}
	return 0;
}

static int mt_get(char *buf, const struct kernel_param *kp)
{
	unsigned int i;
	int n;

	if (mt_state || !mt_start)
		return -EBUSY;
	if (mt_offset >= ARRAY_SIZE(mt_slots))
		return -ERANGE;
	n = scnprintf(buf, PAGE_SIZE, "mem01 %u %u %u %llu %llu %llu %llu %llu %llu %d %d\n",
		      mt_epoch, mt_stride, mt_used, mt_seen, mt_lost, mt_puts,
		      mt_ready, mt_start, mt_stop, mt_left, mt_right);
	for (i = mt_offset; i < mt_used && i < mt_offset + 16; i++) {
		const struct mt_slot *s = &mt_slots[i];
		n += scnprintf(buf+n, PAGE_SIZE-n, "%u %llu %llu %llu %llu %u\n",
				s->generation, s->id, s->delivered,
				s->returned, s->ready, s->status);
	}
	return n;
}
static const struct kernel_param_ops mt_ops = {.set = mt_set, .get = mt_get};
module_param_cb(mt_capture, &mt_ops, NULL, 0600);
#endif
