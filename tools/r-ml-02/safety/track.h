/* Synthetic UP only, single volume, diagnostic array, no exported pointers. */
static unsigned int inject_at;
module_param(inject_at, uint, 0600);
static unsigned int audit[20];
module_param_array_named(audit, audit, uint, NULL, 0400);
static u64 started, changed, held, borrowed;
static struct entry {
	void *key;
	bool active, used;
} entries[128];

enum { FIRST, REUSE, LIVE, PEAK, ACTIVE, MAXACTIVE, BAD, FLOOR, MINLEVEL,
	INJECTED, COMPARES, DIFFER, TESTS, NEWMIN, WALL_LO, WALL_HI,
	HELD_LO, HELD_HI, BORROW_LO, BORROW_HI };

static void integrate(void)
{
	u64 now = ktime_get_ns();
	held += (now - changed) * audit[LIVE];
	borrowed += (now - changed) * audit[ACTIVE];
	changed = now;
}

static void snapshot(void)
{
	integrate();
	audit[WALL_LO] = (u32)(changed - started);
	audit[WALL_HI] = (changed - started) >> 32;
	audit[HELD_LO] = (u32)held;
	audit[HELD_HI] = held >> 32;
	audit[BORROW_LO] = (u32)borrowed;
	audit[BORROW_HI] = borrowed >> 32;
}

enum event { CREATE, TAKE, DROP, DESTROY };
static void track(void *obj, enum event what)
{
	unsigned long flags;
	int i;
	struct entry *e = NULL;

	local_irq_save(flags);
	integrate();
	for (i = 0; i < ARRAY_SIZE(entries); ++i) {
		if (!entries[i].key && !e)
			e = entries + i;
		if (entries[i].key == obj) {
			e = entries + i;
			break;
		}
	}
	if (!e || (!!e->key == (what == CREATE)) || e->active != (what == DROP)) {
		audit[BAD]++;
		goto out;
	}
	switch (what) {
	case CREATE:
		e->key = obj;
		e->used = false;
		audit[LIVE]++;
		audit[PEAK] = max(audit[PEAK], audit[LIVE]);
		break;
	case TAKE:
		audit[e->used ? REUSE : FIRST]++;
		e->used = e->active = true;
		audit[ACTIVE]++;
		audit[MAXACTIVE] = max(audit[MAXACTIVE], audit[ACTIVE]);
		break;
	case DROP:
		e->active = false;
		audit[ACTIVE]--;
		break;
	case DESTROY:
		e->key = NULL;
		audit[LIVE]--;
		break;
	}
out:
	local_irq_restore(flags);
}
