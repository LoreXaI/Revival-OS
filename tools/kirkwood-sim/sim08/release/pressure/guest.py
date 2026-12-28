"""Instrument only the disposable built-in MD on R4."""

import sys
from pathlib import Path

from ... import guest
from ..instrument import once, sources

HERE = Path(__file__).parent
PRE = """
#include <linux/sched/stat.h>
#include <linux/interrupt.h>
static void md08_yield(u32 site)
{
	u32 count, solo, resched, changed, result, pending;
	u64 start, duration;

	if (!phy_on(7)) {
		cond_resched();
		return;
	}
	start = ktime_get_ns();
	count = nr_running();
	solo = single_task_running();
	resched = !!need_resched();
	pending = local_softirq_pending();
	changed = current->nvcsw + current->nivcsw;
	result = cond_resched();
	duration = ktime_get_ns() - start;
	changed = current->nvcsw + current->nivcsw - changed;
	PHY(7, 16, site, count, solo, resched, pending, result, changed,
	    lower_32_bits(start), upper_32_bits(start),
	    lower_32_bits(duration), upper_32_bits(duration), nr_running());
}
"""
TICK = """
	if (phy_on(7)) {
		u32 kind = current == rq->idle ? 0 :
		    !strncmp(current->comm, "smbd", 4) ? 1 :
		    !strncmp(current->comm, "md", 2) ? 2 :
		    current->flags & PF_WQ_WORKER ? 3 :
		    !strncmp(current->comm, "ksoftirqd", 9) ? 4 :
		    current->flags & PF_KTHREAD ? 5 : 6;

		PHY(7, 17, jiffies, rq->nr_running, kind, !!need_resched(),
		    local_softirq_pending());
	}
"""


def build(root, classified=False):
    dst = root / "linux"
    md, raid = sources(
        (root / "md.s5").read_text(), (root / "raid1.stock").read_text(), "original"
    )
    md = once(md, "#include <linux/phy01.h>", "#include <linux/phy01.h>" + PRE)
    if classified:
        md = once(
            md,
            "static void md08_yield",
            (HERE / "classify.inc").read_text() + "static void md08_yield",
        )
        md = once(
            md,
            "solo = single_task_running();",
            "solo = single_task_running();\n\tmd08_ready(site, count);",
        )
    a = md.index("void md_do_sync(")
    b = md.index("EXPORT_SYMBOL_GPL(md_do_sync)", a)
    parts = md[a:b].split("cond_resched();")
    if len(parts) != 3:
        raise ValueError("unexpected sites")
    md = (
        md[:a]
        + parts[0]
        + "md08_yield(1);"
        + parts[1]
        + "md08_yield(2);"
        + parts[2]
        + md[b:]
    )
    core = once(
        (root / "core.stock").read_text(),
        '#include "sched.h"',
        '#include "sched.h"\n#include <linux/phy01.h>',
    )
    anchor = "\tif (housekeeping_cpu(cpu, HK_TYPE_TICK))\n\t\tarch_scale_freq_tick();"
    core = once(core, anchor, TICK + anchor)
    (dst / "kernel/sched/core.c").write_text(core)
    (dst / "drivers/md/md.c").write_text(md)
    (dst / "drivers/md/raid1.c").write_text(raid)


if __name__ == "__main__":
    if sys.argv[1] in ("build", "classify"):
        build(Path(sys.argv[2]), sys.argv[1] == "classify")
    else:
        mask = {"off": 16, "on": 80}[sys.argv.pop()]
        guest.HERE = HERE
        cmd = guest.cmd
        guest.cmd = lambda enabled, p, n, ms: cmd(
            mask if enabled else 0, p, 65535 if enabled else 0, ms
        )
        guest.main()
