"""Guest-only sensitivity of 0009. Keep accounting, gate and RAID1 independent."""
from control import once


def depth(md):
    key="static bool md_sync_may_continue("
    begin=md.index(key)
    end=md.index("\n}",begin)
    f=md[begin:end]
    f=once(f,"bool idle = true;","""bool idle = true;
	int live08, slot08 = -1;
	unsigned int effective08 = MD_SYNC_IO_DEPTH;""")
    f=once(f,"""	if (!init && atomic_read(&mddev->recovery_active) <
	    MD_SYNC_IO_DEPTH * sectors)
		return true;""","""	if (mddev->level == 1 && mddev->raid_disks == 2 &&
	    !mddev->degraded && !mddev->bitmap &&
	    (depth08 == 1 || depth08 == 2 || depth08 == 4 || depth08 == 8))
		effective08 = depth08;
	live08 = atomic_read(&mddev->recovery_active);
	if (!init && probe08 && o8.tests < ARRAY_SIZE(o8.decision)) {
		struct opt08_decision *d;
		slot08 = o8.tests++;
		d = &o8.decision[slot08];
		d->stamp = ktime_get_ns();
		d->active = live08;
		d->threshold = effective08;
		d->pending = md_normal_io_inflight(disk->part0);
		d->result = 0;
	}
	if (!init && live08 < effective08 * sectors)
		return true;""")
    f=once(f,"\treturn idle;","""	if (slot08 >= 0)
		o8.decision[slot08].result = idle ? 1 : 2;
	return idle;""")
    # Define the observer before its first use.
    md=md[:begin]+f+md[end:]
    a=md.index("/* Disposable UP")
    b=md.index("void md_done_sync(",a)
    decl=md[a:b]
    md=md[:a]+md[b:]
    decl=once(decl,"struct opt08_series {","""static unsigned int depth08 = MD_SYNC_IO_DEPTH;
module_param(depth08, uint, 0600);
struct opt08_decision {
	u64 stamp;
	u32 active, threshold, pending, result;
};
struct opt08_series {
	struct opt08_decision decision[1024];
	unsigned int tests;""")
    decl=once(decl,"\treturn 0;",r"""	for (i = 0; i < o8.tests; i++) {
		struct opt08_decision *d = &o8.decision[i];
		seq_printf(s, "DEC %llu %u %u %u %u\n", d->stamp,
			d->active, d->threshold, d->pending, d->result);
	}
	return 0;""")
    return once(md,key,decl+key)
