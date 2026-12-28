"""S5.12 on an isolated UP guest with SCHED_INFO, only with S5+S7."""
from pathlib import Path
import sys

path = Path(sys.argv[1])
s = path.read_text()
def once(anchor, replacement):
    global s
    if s.count(anchor) != 1:
        raise ValueError(anchor)
    s = s.replace(anchor, replacement)

anchor = '#include <linux/phy01.h>'
once(anchor, anchor+'\n#include <linux/sched/stat.h>')
begin = s.index('#define PHY_WAIT(')
end = s.index('\n\n', begin)
old = s[begin:end]
new = r"""/* Current check thread, UP PREEMPT_NONE. Do not refresh rq clocks. */
#if defined(CONFIG_SMP) || !defined(CONFIG_PREEMPT_NONE) || !defined(CONFIG_SCHED_INFO)
#error Requires isolated UP PREEMPT_NONE SCHED_INFO guest
#endif
static void phy_sched_snapshot(unsigned int minor, u32 point, u32 cause)
{
	unsigned long flags;
	u64 runtime, delay;
	u32 state;

	local_irq_save(flags);
	runtime = current->se.sum_exec_runtime;
	delay = current->sched_info.run_delay;
	state = (!!need_resched()) | ((!single_task_running()) << 1);
	PHY(5, 12, minor, point, cause, state,
	    lower_32_bits(runtime), upper_32_bits(runtime),
	    current->nvcsw, current->nivcsw,
	    lower_32_bits(delay), upper_32_bits(delay),
	    current->sched_info.pcount, jiffies);
	local_irq_restore(flags);
}
#define PHY_CHECK_SCHED(point, cause) do { \
	if (phy_on(5) && phy_on(7) && action == ACTION_CHECK) \
		phy_sched_snapshot(mddev->md_minor, point, cause); \
} while (0)
#define PHY_WAIT(event, why) do { \
	PHY_MD(event, jiffies, why, atomic_read(&mddev->recovery_active)); \
	PHY_CHECK_SCHED(event, why); \
} while (0)"""
if 'PHY_MD(event, jiffies, why' not in old:
    raise ValueError(old)
once(old, new)
anchor = 'lower_32_bits(recovery_done), upper_32_bits(recovery_done));'
once(anchor, anchor+'\n\t\tPHY_CHECK_SCHED(6, 0);')
once('#undef PHY_WAIT','#undef PHY_CHECK_SCHED\n#undef PHY_WAIT')
path.write_text(s)
