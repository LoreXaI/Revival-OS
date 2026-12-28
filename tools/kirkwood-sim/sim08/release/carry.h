/* SIM-08, only the single owner md_do_sync of a disposable RAID1 check.
 * A unit is one logical sector. At HZ=100, 1 KiB/s adds 1/50 per tick.
 * Charge actual work since the last test. Reserve 256+127 before the
 * next window, as the last <=128 sector operation may cross its end.
 */
struct md08_carry {
	u32 rate, stamp, small, extra, whole, rem, goal, cap;
};

static inline int md08_update(struct md08_carry *g, u32 now, u32 rate, u32 sent)
{
	u32 elapsed = now - g->stamp;
	u32 partial, ticks;

	if (rate < 1000 || rate > 1000000 || sent > 383)
		return -1;
	if (g->rate != rate) {
		g->small = rate / 50;
		g->extra = rate % 50;
		g->goal = 8 * rate / 50;
		if (g->goal < 512)
			g->goal = 512;
		g->cap = 12 * rate / 50;
		if (g->cap < 512)
			g->cap = 512;
		g->whole = g->rate ? 383 : g->goal;
		g->rate = rate;
		g->rem = 0;
	} else if (elapsed) {
		if (elapsed >= 32) {
			g->whole = g->cap;
		} else {
			g->whole += elapsed * g->small;
			partial = g->rem + elapsed * g->extra;
			if (elapsed == 1) {
				if (partial >= 50) {
					partial -= 50;
					g->whole++;
				}
			} else {
				/* Constant divisor on delayed updates only. */
				g->whole += partial / 50;
				partial %= 50;
			}
			g->rem = partial;
		}
		if (g->whole >= g->cap) {
			g->whole = g->cap;
			g->rem = 0;
		}
	}
	g->stamp = now;
	if (g->whole < sent)
		return -1;
	g->whole -= sent;
	if (g->whole >= 383)
		return 0;
	partial = (g->goal - g->whole) * 50 - g->rem;
	for (ticks = 1; ticks < 10; ticks++)
		if (partial <= ticks * rate)
			break;
	return ticks;
}
