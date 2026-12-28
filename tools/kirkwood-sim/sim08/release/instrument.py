"""Generate disposable ARM926 sources over the exact S5 ABI 1 base."""

import sys
from pathlib import Path

from sim08.variant import apply

HERE = Path(__file__).parent


def once(text, key, new):
    if text.count(key) != 1:
        raise ValueError(key)
    return text.replace(key, new)


def sources(md, raid, mode):
    if mode == "smooth":
        md = apply(md, "smooth")
    elif mode in ("gate", "deadline", "sectors"):
        anchor = "\tsector_t last_check;"
        md = once(
            md,
            anchor,
            anchor
            + """
	sector_t gate_sent = 0;
	u32 gate_rate = 0, gate_tick = 0, gate_credit = 0;
	bool gate_disabled = false;""",
        )
        if mode == "deadline":
            md = once(md, "gate_credit = 0;", "windows = 0;\n\ts32 debt = 0;")
        begin = md.index("\t\tif (currspeed > limit_min) {", md.index("PHY_MD(6,"))
        end = md.index("\t\t\tif (!md_sync_may_continue", begin)
        template = "gate" if mode == "sectors" else mode
        body = (HERE / (template + ".inc")).read_text()
        if mode == "sectors":
            # 100 units per 512 B sector. Keep the fractional credit in the
            # same word as whole sectors, including at the saturation limit.
            for old, new in (
                ("128 * HZ", "256 * HZ"),
                ("8 * rate", "16 * rate"),
                ("12 * rate) + unit - 1", "24 * rate) + unit - 2"),
                ("(u32)(delta / 2)", "(u32)delta"),
                ("elapsed * rate", "elapsed * (rate << 1)"),
                (
                    "if (gate_credit < unit)\n\t\t\t\tticks = min(10U, DIV_ROUND_UP(goal - gate_credit, rate));",
                    """if (gate_credit < unit) {
				u32 per_tick = rate << 1;
				u32 gap = goal - gate_credit;

				/* Least useful timeout, capped for cancellation.
				 * Test 8 ticks first on the common path. */
				if (gap > 7 * per_tick && gap <= 8 * per_tick)
					ticks = 8;
				else
					for (ticks = 1; ticks < 10; ticks++)
						if (gap <= ticks * per_tick)
							break;
			}""",
                ),
            ):
                body = once(body, old, new)
        md = md[:begin] + body + md[end:]
    else:
        raise ValueError(mode)
    raid = once(
        raid, '#include "raid1.h"', '#include "raid1.h"\n#include <linux/phy01.h>'
    )
    anchor = "\tsmp_mb__after_atomic();\n\n\t/* For these conditions"
    raid = once(
        raid,
        anchor,
        """	smp_mb__after_atomic();
	PHY(5, 13, conf->mddev->md_minor, idx, lower_32_bits(sector_nr),
	    atomic_read(&conf->barrier[idx]), atomic_read(&conf->nr_pending[idx]));

	/* For these conditions""",
    )
    anchor = "\tatomic_dec(&conf->barrier[idx]);\n\tatomic_dec(&conf->nr_sync_pending);"
    raid = once(
        raid,
        anchor,
        """	PHY(5, 14, conf->mddev->md_minor, idx, lower_32_bits(sector_nr),
	    atomic_read(&conf->barrier[idx]));
"""
        + anchor,
    )
    return md, once(
        raid,
        "\treturn _wait_barrier(conf, idx, nowait);",
        """	if (phy_on(5)) {
		u64 start = ktime_get_ns();
		int raised = atomic_read(&conf->barrier[idx]);
		bool ok = _wait_barrier(conf, idx, nowait);
		u64 duration = ktime_get_ns() - start;

		PHY(5, 15, conf->mddev->md_minor, idx, raised, ok,
		    lower_32_bits(duration), upper_32_bits(duration));
		return ok;
	}
	return _wait_barrier(conf, idx, nowait);""",
    )


if __name__ == "__main__":
    root = Path(sys.argv[1])
    dst = root / "linux/drivers/md"
    a, b = sources(
        (root / "md.s5").read_text(), (root / "raid1.stock").read_text(), sys.argv[2]
    )
    (dst / "md.c").write_text(a)
    (dst / "raid1.c").write_text(b)
