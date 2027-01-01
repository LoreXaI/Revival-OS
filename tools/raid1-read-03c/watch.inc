/* ARM926 only. One pinned test file, 1 GiB + at most 546 MiB. */
#define RC_BASE (1U << 18)
#define RC_PAGES (546U << 8)
static DECLARE_BITMAP(rc_extra, RC_PAGES);
static struct address_space *rc_mapping;
static struct {
	u32 base, added, used, resident, mark_present, mark_set;
	u32 base_fail, alloc_fail, add_fail, before, after, injected;
	u32 short_window, full_window, denied, reused;
	u32 direct[5], lost;
} rc;
void rr_observe(struct address_space *, pgoff_t, bool);
void rr_observe(struct address_space *mapping, pgoff_t idx, bool consumed)
{
	unsigned long slot = idx - RC_BASE;

	if (READ_ONCE(rc_mapping) != mapping || slot >= RC_PAGES)
		return;
	if (test_and_clear_bit(slot, rc_extra)) {
		if (consumed)
			rc.used++;
		else
			rc.reused++;
	}
}

/* Uniprocessor guest. Classify the calling task at try_to_free_pages. */
static struct { struct task_struct *task; int type; } rc_wait[4];
void rr_scope(struct address_space *, int);
void rr_direct(void);
void rr_scope(struct address_space *mapping, int type)
{
	int j;

	if (mapping != READ_ONCE(rc_mapping))
		return;
	for (j = 0; j < ARRAY_SIZE(rc_wait); j++)
		if (rc_wait[j].task == current) {
			if (type < 0)
				rc_wait[j].task = NULL;
			else
				rc_wait[j].type = type;
			return;
		}
	if (type < 0)
		return;
	for (j = 0; j < ARRAY_SIZE(rc_wait); j++)
		if (!rc_wait[j].task) {
			rc_wait[j].task = current;
			rc_wait[j].type = type;
			return;
		}
	rc.lost++;
}
void rr_direct(void)
{
	int j;

	for (j = 0; j < ARRAY_SIZE(rc_wait); j++)
		if (rc_wait[j].task == current) {
			rc.direct[rc_wait[j].type]++;
			break;
		}
}
