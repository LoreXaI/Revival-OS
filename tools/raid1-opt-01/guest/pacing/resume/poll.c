/* Synthetic UP guest only. A second read must not consume the 0009 baselines. */
static void poll08(struct mddev *mddev, unsigned long baseline)
{
	struct block_device *volume = mddev->gendisk->part0;
	struct md_rdev *rdev;
	u64 begin = record08 ? ktime_get_ns() : 0;
	unsigned int bits = 0;

	if (part_stat_read_accum(volume, sectors) > baseline)
		bits |= 1;
	if (md_normal_io_inflight(volume))
		bits |= 2;
	rcu_read_lock();
	rdev_for_each_rcu(rdev, mddev) {
		struct block_device *part = rdev->bdev;
		unsigned long other;

		if (!bdev_is_partition(part))
			continue;
		other = part_stat_read_accum(part->bd_disk->part0, sectors) -
			part_stat_read_accum(part, sectors);
		if (other > (unsigned int)rdev->last_events)
			bits |= 4;
	}
	rcu_read_unlock();
	if (record08) {
		log08(30, ktime_get_ns() - begin);
		log08(31, bits);
	}
	/* A single chance, even if a recent reader has yet to submit again. */
	if ((bits & 6) || !(bits & 1))
		yield();
}
