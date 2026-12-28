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
			const u32 unit = 128 * HZ;
			u32 elapsed = speed_tick - gate_tick;
			u32 goal, bound, cost, ticks = 0;
			sector_t delta = io_sectors - gate_sent;

			if (rate < 1000 || rate > 1000000 || rate < limit_min ||
			    delta > window || (delta & 1))
				goto fallback;
			goal = max(2 * unit, 8 * rate);
			bound = max(2 * unit, 12 * rate) + unit - 1;
			cost = (u32)(delta / 2) * HZ;
			if (gate_rate != rate)
				gate_credit = gate_rate ? unit : goal;
			else if (elapsed >= 64)
				gate_credit = bound;
			else
				gate_credit = min(bound, gate_credit + elapsed * rate);
			if (gate_credit < cost)
				goto fallback;
			gate_credit -= cost;
			gate_tick = speed_tick;
			gate_rate = rate;
			gate_sent = io_sectors;
			if (gate_credit < unit)
				ticks = min(10U, DIV_ROUND_UP(goal - gate_credit, rate));
			PHY_MD(12, speed_tick, rate, gate_credit, ticks,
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
