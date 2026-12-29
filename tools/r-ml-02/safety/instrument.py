"""Add lifetime diagnostics to a disposable copy after the R-ML-01 transform."""
from pathlib import Path
import sys

md = Path(sys.argv[1]) / "drivers/md"
p = md / "raid1.c"
s = p.read_text()


def once(old, new):
    global s
    if s.count(old) != 1:
        raise ValueError(old)
    s = s.replace(old, new)


once('#include "pool-pages.inc"', Path(__file__).with_name("track.h").read_text() +
     '\n#include "pool-pages.inc"')
once("ac[4]++;", "ac[4]++;\n\ttrack(r1_bio, CREATE);")
once("ac[5]++;", "ac[5]++;\n\ttrack(r1bio, DESTROY);")
once("ac[6]++;", "ac[6]++;\n\ttrack(r1_bio, DROP);")
once("mempool_exit(&conf->r1buf_pool);", "mempool_exit(&conf->r1buf_pool);\n\tsnapshot();")
once("ac[10]++;", """ac[10]++;
	audit[FLOOR] += READ_ONCE(conf->r1buf_pool.curr_nr) <= RESYNC_DEPTH;""")
once("ac[13] = max", """track(r1bio, TAKE);
	audit[MINLEVEL] = min(audit[MINLEVEL], (unsigned int)READ_ONCE(conf->r1buf_pool.curr_nr));
	ac[13] = max""")
once("bio->bi_private = rps;", """bio->bi_private = rps;
		if (bio->bi_status || bio->bi_end_io || bio->bi_iter.bi_size ||
		    bio->bi_vcnt || bio->bi_next || rps->raid_bio != r1bio)
			audit[BAD]++;""")
once("ac[9] = ac[4];", """ac[9] = ac[4];
		audit[NEWMIN] = conf->r1buf_pool.min_nr;
		audit[MINLEVEL] = conf->r1buf_pool.curr_nr;""")
once("memset(ac, 0, sizeof(ac));", """memset(ac, 0, sizeof(ac));
		memset(audit, 0, sizeof(audit));
		memset(entries, 0, sizeof(entries));
		if (labactive(conf->mddev))
			test_tails(conf->mddev);
		held = borrowed = 0;
		started = changed = ktime_get_ns();""")
anchor = "static void process_checks(struct r1bio *r1_bio)\n{"
if 'static noinline bool raid1_different(' not in s:
    once(anchor, """static noinline bool raid1_different(struct mddev *mddev, const void *a,
				    const void *b, unsigned int len)
{
	return memcmp(a, b, len) != 0;
}

""" + anchor)
    once("if (memcmp(page_address(ppages[j]),", "if (raid1_different(mddev, page_address(ppages[j]),")
once("if (raid1_different(mddev, page_address(ppages[j]),",
     "if (observed_diff(mddev, page_address(ppages[j]),")
once(anchor, Path(__file__).with_name("tails.h").read_text() + "\n" + anchor)
p.write_text(s)
p = md / "pool-pages.inc"
s = p.read_text()
once('rp->pages[i] = alloc_page(gfp_flags);', '''if (inject_at && ac[3] == inject_at && i == 5 && !audit[INJECTED]) {
			audit[INJECTED]++;
			goto out_free;
		}
		rp->pages[i] = alloc_page(gfp_flags);''')
p.write_text(s)
