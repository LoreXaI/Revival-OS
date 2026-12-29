"""Instrument only the synthetic uniprocessor RAID1 translation unit."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"drivers/md/raid1.c"
s=p.read_text()
def repl(a,b):
    global s
    if s.count(a)!=1:
        raise ValueError(a)
    s=s.replace(a,b)

repl('#include "raid1-10.c"',r'''/* One disposable guest, md0 only. Read counters only after check. */
static unsigned int labpool;
module_param(labpool, uint, 0600);
static unsigned int ac[14];
module_param_array_named(poolcounts, ac, uint, NULL, 0400);
static bool labactive(struct mddev *mddev)
{
	return mddev->raid_disks == 2 && !mddev->degraded && !mddev->bitmap &&
		!mddev_is_clustered(mddev) &&
		test_bit(MD_RECOVERY_REQUESTED, &mddev->recovery) &&
		test_bit(MD_RECOVERY_CHECK, &mddev->recovery) &&
		!test_bit(MD_RECOVERY_INTR, &mddev->recovery);
}
#include "pool-pages.inc"''')
src=(p.parent/"raid1-10.c").read_text()
assert src.count('rp->pages[i] = alloc_page(gfp_flags);')==1
src=src.replace('rp->pages[i] = alloc_page(gfp_flags);','rp->pages[i] = alloc_page(gfp_flags);\n\t\tac[0]++;\n\t\tac[1] += !!rp->pages[i];')
src=src.replace('put_page(rp->pages[i]);','{ put_page(rp->pages[i]); ac[2]++; }')
(p.parent/"pool-pages.inc").write_text(src)
repl('r1_bio = r1bio_pool_alloc(gfp_flags, pi);','ac[3]++;\n\tr1_bio = r1bio_pool_alloc(gfp_flags, pi);')
repl('r1_bio->master_bio = NULL;\n\n\treturn r1_bio;', 'r1_bio->master_bio = NULL;\n\tac[4]++;\n\n\treturn r1_bio;')
repl('/* resync pages array stored', 'ac[5]++;\n\t/* resync pages array stored')
repl('mempool_free(r1_bio, &conf->r1buf_pool);','ac[6]++;\n\tmempool_free(r1_bio, &conf->r1buf_pool);')
repl('mempool_exit(&conf->r1buf_pool);','ac[7] = conf->r1buf_pool.curr_nr;\n\tmempool_exit(&conf->r1buf_pool);')
repl('''return mempool_init(&conf->r1buf_pool, buffs, r1buf_pool_alloc,
			    r1buf_pool_free, conf->poolinfo);''',r'''{
		int err;
		memset(ac, 0, sizeof(ac));
		err = mempool_init(&conf->r1buf_pool, buffs, r1buf_pool_alloc,
				   r1buf_pool_free, conf->poolinfo);
		if (!err && labactive(conf->mddev) && labpool)
			ac[8] = !!mempool_resize(&conf->r1buf_pool,
					buffs + (labpool == 3 ? 8 : 32));
		ac[9] = ac[4];
		return err;
	}''')
repl('struct r1bio *r1bio = mempool_alloc(&conf->r1buf_pool, GFP_NOIO);','struct r1bio *r1bio = NULL;')
repl('''	for (i = conf->poolinfo->raid_disks; i--; ) {
		bio = r1bio->bios[i];''',r'''	/* Only the producer removes elements, returns can increase curr_nr. */
	ac[10]++;
	if ((labpool == 2 || labpool == 3) && labactive(conf->mddev) &&
	    READ_ONCE(conf->r1buf_pool.curr_nr) > RESYNC_DEPTH) {
		r1bio = mempool_alloc_preallocated(&conf->r1buf_pool);
		if (r1bio)
			ac[11]++;
	}
	if (!r1bio) {
		unsigned int before = ac[4];
		r1bio = mempool_alloc(&conf->r1buf_pool, GFP_NOIO);
		if (ac[4] == before)
			ac[12]++;
	}
	ac[13] = max(ac[13], ac[10] - ac[6]);
	for (i = conf->poolinfo->raid_disks; i--; ) {
		bio = r1bio->bios[i];''')
p.write_text(s)
