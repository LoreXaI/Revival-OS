		/* Guest only, two healthy mirrors and explicit CHECK. Count
		 * issued KiB, not both devices or completed requests. The first
		 * 128 KiB have already entered MD. Bound any additional offer
		 * before the next sync_request can acquire its barrier.
		 */
		if (action == ACTION_CHECK && mddev->level == 1 &&
		    mddev->raid_disks == 2 && !mddev->degraded &&
		    !mddev->bitmap && window == 256 && HZ == 100 &&
		    !gate_disabled) {
			u32 rate = limit_max ? limit_max : speed_max(mddev);
			u32 elapsed = speed_tick - gate_tick;
			u32 ticks = 0;
			sector_t delta = io_sectors - gate_sent;
			s32 floor;

			if (rate < 1000 || rate > 1000000 || rate < limit_min ||
			    (delta && delta != window))
				goto fallback;
			floor = -8 * (s32)rate;
			if (gate_rate != rate)
				debt = 0;
			else if (elapsed >= 64)
				debt = floor - 128 * HZ;
			else
				debt -= (s32)(elapsed * rate);
			debt = max(floor, debt + (s32)(delta / 2) * HZ);
			windows += !!delta;
			gate_tick = speed_tick;
			gate_rate = rate;
			gate_sent = io_sectors;
			if (debt >= 10 * (s32)rate || windows >= 32) {
				ticks = debt > 0 ? min(10U, DIV_ROUND_UP((u32)debt, rate)) : 1;
				windows = 0;
			}
			PHY_MD(12, speed_tick, rate, (u32)debt, ticks,
			       lower_32_bits(io_sectors));
			if (ticks) {
				PHY_WAIT(7, 6);
				set_current_state(TASK_INTERRUPTIBLE);
				if (!test_bit(MD_RECOVERY_INTR, &mddev->recovery))
					schedule_timeout(ticks);
				__set_current_state(TASK_RUNNING);
				PHY_WAIT(8, 6);
				goto repeat;
			}
			goto contention;
		}
fallback:
		gate_disabled = true;
		if (currspeed > limit_min && currspeed > limit_max) {
			PHY_WAIT(7, 1);
			msleep(500);
			PHY_WAIT(8, 1);
			goto repeat;
		}
contention:
		if (currspeed > limit_min) {
