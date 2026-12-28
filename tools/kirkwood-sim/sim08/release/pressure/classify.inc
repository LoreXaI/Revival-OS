#include <linux/sched/signal.h>
/* One virtual CPU, one check thread. Only class counts in the added payload. */
static void md08_ready(u32 site, u32 count)
{
	static u32 interval;
	struct task_struct *p, *t;
	u32 md = 0, raid = 0, srv = 0, kernel = 0, user = 0, workers = 0;
	u64 stamp;

	if (++interval != 61)
		return;
	interval = 0;
	stamp = ktime_get_ns();
	rcu_read_lock();
	for_each_process_thread(p, t) {
		if (t == current || !READ_ONCE(t->on_rq))
			continue;
		if (!strncmp(t->comm, "smbd", 4))
			srv++;
		else if (!strncmp(t->comm, "md0_raid1", 9))
			raid++;
		else if (!strncmp(t->comm, "md", 2))
			md++;
		else if (t->flags & PF_WQ_WORKER)
			workers++;
		else if (t->flags & PF_KTHREAD)
			kernel++;
		else
			user++;
	}
	rcu_read_unlock();
	PHY(7, 18, site, count, nr_running(), raid, md, srv, workers, kernel,
	    user, lower_32_bits(stamp), upper_32_bits(stamp));
}
