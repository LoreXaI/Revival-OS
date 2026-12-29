"""Generate one isolated prototype per build. No changes to block/bio.c."""
from pathlib import Path
import sys, difflib
tag=sys.argv[1]
assert tag in ('obj','cache','ref','probe-cache')
md=Path("linux/drivers/md")
src=Path("original")
def once(s, needle, replacement):
    assert s.count(needle)==1,needle
    return s.replace(needle,replacement)

changes=[]
for f in ('raid1.h','raid1.c','md.c'):
    orig=(src/f).read_text()
    s=orig
    if tag=='obj' and f=='raid1.h':
        s=once(s,'struct r1conf {','struct r1conf {\n\tstruct r1bio *ordinary_spare;')
    if tag=='obj' and f=='raid1.c':
        s=once(s,'\tput_all_bios(conf, r1_bio);\n\tmempool_free', '''\tput_all_bios(conf, r1_bio);
	/* Only cache surplus. Always refill the forward-progress pool first. */
	if (mempool_is_saturated(&conf->r1bio_pool) &&
	    !cmpxchg(&conf->ordinary_spare, NULL, r1_bio))
		return;
	mempool_free''')
        s=once(s,'\tr1_bio = mempool_alloc(&conf->r1bio_pool, GFP_NOIO);','''\tr1_bio = xchg(&conf->ordinary_spare, NULL);
	if (r1_bio)
		memset(r1_bio, 0, offsetof(struct r1bio, bios[conf->poolinfo->raid_disks]));
	else
		r1_bio = mempool_alloc(&conf->r1bio_pool, GFP_NOIO);''')
        s=once(s,'\toldpool = conf->r1bio_pool;', '''\tkfree(xchg(&conf->ordinary_spare, NULL));
	oldpool = conf->r1bio_pool;''')
        s=once(s,'\n\tmempool_exit(&conf->r1bio_pool);','\n\tkfree(conf->ordinary_spare);\n\tmempool_exit(&conf->r1bio_pool);')
    if tag.endswith('cache') and f=='md.c':
        if tag.startswith('probe'):s=(md/f).read_text()
        s=once(s,'&mddev->bio_set, BIO_POOL_SIZE, 0, BIOSET_NEED_BVECS);','&mddev->bio_set, BIO_POOL_SIZE, 0,\n\t\t\t  BIOSET_NEED_BVECS | BIOSET_PERCPU_CACHE);')
        s=once(s,'offsetof(struct md_io_clone, bio_clone), 0);','offsetof(struct md_io_clone, bio_clone), BIOSET_PERCPU_CACHE);')
        k='opt_clone(2, ' if tag.startswith('probe') else 'bio_alloc_clone('
        s=once(s,'\tstruct bio *clone =\n\t\t'+k+'bdev, *bio, GFP_NOIO, &mddev->io_clone_set);','''\tstruct bio *clone;

	/* Lab only. Give a private view the hint, never modify the caller's bio. */
	if (mddev->level == 1 && (bio_op(*bio) == REQ_OP_READ ||
				  bio_op(*bio) == REQ_OP_WRITE)) {
		struct bio view = **bio;

		view.bi_opf |= REQ_ALLOC_CACHE;
		clone = '''+k+'''bdev, &view, GFP_NOIO, &mddev->io_clone_set);
	} else {
		clone = '''+k+'''bdev, *bio, GFP_NOIO, &mddev->io_clone_set);
	}''')
    if tag.startswith("probe") and f!='md.c':continue
    if s!=orig:
        changes+=difflib.unified_diff(orig.splitlines(True),s.splitlines(True),fromfile='a/drivers/md/'+f,tofile='b/drivers/md/'+f)
    (md/f).write_text(s)
if tag in ('obj','cache'):Path(tag+'.patch').write_text(''.join(changes))
