/* GPL-2.0-only. Guest only. H3 test configuration uniprocessor, no preemption.
 * Passive in-memory counters at the first page-cache lookup per data page.
 * The two bands cover [0,117) and [117,264) MiB. */
#define U_PAGES (272 * 256)
struct u_band {
	unsigned int first[3][3], locks[3], jobs[2], sectors[2], repeat, skip, skipped_marker, alloc, add;
	u64 ns[3];
};
static struct u_band ub[2];
static unsigned char origin[U_PAGES], first[U_PAGES];
static struct readahead_control *wide_call[4];

static bool relevant(struct inode *i, unsigned long idx)
{
	return align_on && i && i->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
	       i_size_read(i) == (272U << 20) && idx < U_PAGES;
}

static void remember(struct readahead_control *rac, bool start)
{
	int j;
	for (j=0; j<4; j++)
		if (wide_call[j] == (start ? NULL : rac)) {
			wide_call[j] = start ? rac : NULL;
			return;
		}
	pr_warn("GF overflow\n");
}

void useful_issue(struct inode *, struct readahead_control *, unsigned long, unsigned int);
void useful_issue(struct inode *i, struct readahead_control *rac, unsigned long idx, unsigned int n)
{
	unsigned int wide=0, j;
	if (!relevant(i,idx))
		return;
	for (j=0; rac && j<4; j++)
		wide |= wide_call[j]==rac;
	ub[idx>=117*256].jobs[wide]++;
	for (j=idx;j<idx+n && j<U_PAGES;j++) {
		ub[j>=117*256].sectors[wide]+=8;
		ub[j>=117*256].repeat+=!!origin[j];
		origin[j]=1+wide;
	}
}

void useful_lookup(struct address_space *, unsigned long, struct folio_batch *);
void useful_lookup(struct address_space *m, unsigned long idx, struct folio_batch *b)
{
	unsigned int j;
	if (!relevant(m->host,idx))
		return;
	if (!folio_batch_count(b) && !first[idx]) {
		first[idx]=3;
		ub[idx>=117*256].first[origin[idx]][2]++;
	}
	for(j=0;j<folio_batch_count(b);j++) {
		struct folio *f=b->folios[j];
		unsigned long p=f->index;
		if (p>=U_PAGES || first[p])
			continue;
		first[p]=folio_test_uptodate(f)?1:2;
		ub[p>=117*256].first[origin[p]][first[p]-1]++;
	}
}

void useful_lock(struct address_space *, unsigned long, u64);
void useful_lock(struct address_space *m, unsigned long idx, u64 dt)
{
	if (relevant(m->host,idx) && first[idx]) {
		ub[idx>=117*256].locks[first[idx]-1]++;
		ub[idx>=117*256].ns[first[idx]-1]+=dt;
	}
}

static void useful_show(struct seq_file *s)
{
	int i, j;
	for(i=0;i<2;i++) {
		struct u_band *b=ub+i;
		seq_printf(s,"USE %d",i);
		for(j=0;j<3;j++)
			seq_printf(s," %u %u %u %u %llu",
				b->first[j][0],b->first[j][1],b->first[j][2],b->locks[j],b->ns[j]);
		seq_printf(s," %u %u %u %u %u %u %u %u %u\n",b->jobs[0],b->jobs[1],
			b->sectors[0],b->sectors[1],b->repeat,b->skip,b->skipped_marker,b->alloc,b->add);
	}
}
