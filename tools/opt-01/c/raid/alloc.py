"""Per-pool diagnostic callbacks in the guest only. Keep the block layer stock."""
from pathlib import Path
import sys
tag=sys.argv[1]
assert tag in ('cache','obj','ref')
path=Path('linux/drivers/md')
p=path/'md.c'
s=p.read_text()
where='static void md_end_clone_io(struct bio *bio)\n{'
assert where in s
pre=r'''
static atomic_t attempts[3], failures[3];
void opt_attempt(unsigned int k, bool fail);
void opt_attempt(unsigned int k, bool fail)
{
	atomic_inc(&attempts[k]);
	if (fail)
		atomic_inc(&failures[k]);
}
EXPORT_SYMBOL_GPL(opt_attempt);
static void *opt_slab1(gfp_t gfp, void *data)
{
	void *p = mempool_alloc_slab(gfp, data);
	opt_attempt(1, !p);
	return p;
}
static void *opt_slab2(gfp_t gfp, void *data)
{
	void *p = mempool_alloc_slab(gfp, data);
	opt_attempt(2, !p);
	return p;
}
static int opt_show(struct seq_file *m, void *v)
{
	seq_printf(m, "SLABS %d %d %d %d %d %d\n",
		atomic_read(attempts), atomic_read(attempts+1), atomic_read(attempts+2),
		atomic_read(failures), atomic_read(failures+1), atomic_read(failures+2));
	return 0;
}
'''
start=s.index('/* We want to start with the refcount at zero */')
s=s[:start]+'''WARN_ON(mddev->io_clone_set.bio_pool.alloc != mempool_alloc_slab ||
		    mddev->bio_set.bio_pool.alloc != mempool_alloc_slab);
	mddev->io_clone_set.bio_pool.alloc = opt_slab1;
	mddev->bio_set.bio_pool.alloc = opt_slab2;
	''' +s[start:]
s=s.replace('int mddev_init(',pre+'int mddev_init(',1)
assert pre in s
s=s.replace('\tmd_geninit();','\tmd_geninit();\n\tproc_create_single("opt_io",0400,NULL,opt_show);')
p.write_text(s)
p=path/'raid1.c'
s=p.read_text().replace('static void * r1bio_pool_alloc(', 'extern void opt_attempt(unsigned int k, bool fail);\nstatic void * r1bio_pool_alloc(',1)
assert s.count('return kzalloc(size, gfp_flags);')==1
p.write_text(s.replace('return kzalloc(size, gfp_flags);','void *p = kzalloc(size, gfp_flags);\n\topt_attempt(0, !p);\n\treturn p;'))
