"""Instrument md.c only in a private copy. Keep the 0009 contention decision."""
from hashlib import sha256
from pathlib import Path
import sys


def verified(path,digest):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError(path)
    return raw.decode()


def once(text, key, new):
    if text.count(key)!=1:
        raise ValueError(key)
    return text.replace(key,new)


def prepare(md, carry):
    head=r"""
/* Disposable UP guest, one MD, one owner, one callback stream. */
static bool probe08, gate08;
module_param(probe08, bool, 0600);
module_param(gate08, bool, 0600);
struct opt08_series {
	u64 start, issue[1024], done[1024];
	unsigned int in[1024], n, m, waits, drains, rejected;
};
static struct opt08_series o8;

static int opt08_show(struct seq_file *s, void *v)
{
	unsigned int i;
	seq_printf(s, "OBS %llu %u %u %u %u %u\n", o8.start,
		   o8.n, o8.m, o8.waits, o8.drains, o8.rejected);
	for (i = 0; i < min(o8.n, 1024U); i++)
		seq_printf(s, "PAIR %llu %llu %u\n", o8.issue[i],
			   o8.done[i], o8.in[i]);
	return 0;
}
"""
    k="void md_done_sync(struct mddev *mddev, int blocks, int ok)\n{"
    md=once(md,k,head+k+"""
	if (probe08 && test_bit(MD_RECOVERY_CHECK, &mddev->recovery)) {
		if (o8.m < 1024)
			o8.done[o8.m] = ktime_get_ns();
		o8.m++;
	}""")
    k='proc_create("mdstat", S_IRUGO, NULL, &mdstat_proc_ops);'
    md=once(md,k,k+'\n\tproc_create_single("opt08", 0400, NULL, opt08_show);')
    k="void md_do_sync(struct md_thread *thread)"
    md=once(md,k,carry+"\n"+k)
    md=once(md,"\tsector_t last_check;","""	sector_t last_check, sent08 = 0;
	struct md08_carry g08 = { 0 };
	bool use08;""")
    k="window = 32 * (PAGE_SIZE / 512);"
    md=once(md,k,k+"""
	use08 = gate08 && HZ == 100 && action == ACTION_CHECK &&
		mddev->level == 1 && mddev->raid_disks == 2 &&
		!mddev->degraded && !mddev->bitmap && window == 256;
	if (action == ACTION_CHECK && probe08) {
		memset(&o8, 0, sizeof(o8));
		o8.start = ktime_get_ns();
	}""")
    k="sectors = mddev->pers->sync_request(mddev, j, max_sectors,"
    md=once(md,k,"""if (probe08 && action == ACTION_CHECK) {
			if (o8.n < 1024) {
				o8.issue[o8.n] = ktime_get_ns();
				o8.in[o8.n] = atomic_read(&mddev->recovery_active);
			}
			o8.n++;
		}
		"""+k)
    k="""		if (currspeed > speed_min(mddev)) {
			if (currspeed > speed_max(mddev)) {
				msleep(500);"""
    md=once(md,k,"""		if (use08) {
			sector_t delta = io_sectors - sent08;
			u32 rate = speed_max(mddev);
			int ticks = (delta > 383 || rate < speed_min(mddev)) ?
				-1 : md08_update(&g08, jiffies, rate, (u32)delta);

			if (ticks < 0) {
				use08 = false;
				if (probe08)
					o8.rejected++;
			} else {
				sent08 = io_sectors;
				if (ticks) {
					if (probe08)
						o8.waits++;
					set_current_state(TASK_INTERRUPTIBLE);
					if (!test_bit(MD_RECOVERY_INTR, &mddev->recovery))
						schedule_timeout(ticks);
					__set_current_state(TASK_RUNNING);
					goto repeat;
				}
			}
		}
		if (currspeed > speed_min(mddev)) {
			if (!use08 && currspeed > speed_max(mddev)) {
				if (probe08)
					o8.waits++;
				msleep(500);""")
    k="if (!md_sync_may_continue(mddev, action,"
    return once(md,k,k).replace("&normal_io_events, false)) {","&normal_io_events, false)) {\n\t\t\t\tif (probe08)\n\t\t\t\t\to8.drains++;")


if __name__=="__main__":
    path=Path(sys.argv[1])/"drivers/md/md.c"
    md=verified(path,"a35c725362a78ab10d8df88ec8b8823107c49895931f9a8905f97bde1112ced1")
    carry=verified(Path(sys.argv[2])/"carry.h","e435fbf84b48070f7387176b3ef2f9d4661625c905975fb34951ee79f3fd829c")
    from depth import depth
    path.write_text(depth(prepare(md,carry)))
