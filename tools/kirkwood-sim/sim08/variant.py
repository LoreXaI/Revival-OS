"""Isolated guest diagnostics. Keep the two interventions independently selectable."""

import sys
from pathlib import Path


def apply(source, profile):
    assert profile in ("native", "short", "fine", "smooth", "tight")
    wait = "\t\t\t\tPHY_WAIT(7, 1);\n\t\t\t\tmsleep(500);"
    speed = (
        "\t\tcurrspeed = ((unsigned long)(recovery_done - mddev->resync_mark_cnt))/2"
    )
    assert source.count(wait) == source.count(speed) == 1
    if profile in ("short", "smooth", "tight"):
        delay = 20 if profile == "tight" else 100
        source = source.replace(
            wait, wait.replace("500", f"action == ACTION_CHECK ? {delay} : 500")
        )
    if profile in ("fine", "smooth", "tight"):
        source = source.replace(
            speed,
            """		if (action == ACTION_CHECK)
			currspeed = div_u64((u64)((unsigned long)
				(recovery_done - mddev->resync_mark_cnt) / 2) * HZ,
				(u32)(speed_tick - mddev->resync_mark) + 1) + 1;
		else
	"""
            + speed,
        )
    return source


if __name__ == "__main__":
    sys.stdout.write(apply(Path(sys.argv[2]).read_text(), sys.argv[1]))
