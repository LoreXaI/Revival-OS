"""Instrument the standalone guest module only, synthetic md0, UP."""
from pathlib import Path
import sys

KEYS = "cycle private attempts built destroyed pages got put refbad taken returned fast floor fault initial closed".split()


def replace(s, old, new, n=1):
    if s.count(old) != n:
        raise ValueError(old)
    return s.replace(old, new)


def generate(tmp):
    md = tmp / "linux/drivers/md"
    page = (md / "raid1-10.c").read_text()
    page = replace(page, "rp->pages[i] = alloc_page(gfp_flags);", """if (inj == 2 && book[B_attempts] == 37 && i == 5) {
			book[B_fault]++;
			goto out_free;
		}
		rp->pages[i] = alloc_page(gfp_flags);
		if (rp->pages[i])
			book[B_pages]++;""")
    page = replace(page, "put_page(rp->pages[i]);", """{
			if (book[B_private] && page_ref_count(rp->pages[i]) != 1)
				book[B_refbad]++;
			book[B_put]++;
			put_page(rp->pages[i]);
		}""", 2)
    page = replace(page, "get_page(rp->pages[i]);", "{ book[B_got]++; get_page(rp->pages[i]); }")
    (md / "audit-pages.inc").write_text(page)
    s = (tmp / "U.c").read_text()
    s = replace(s, '#include "raid1-10.c"', """
enum { """ + ", ".join("B_"+k for k in KEYS) + """, B_count };
static unsigned int inj, generation;
static unsigned int book[B_count];
module_param(inj, uint, 0600);
module_param_array_named(book, book, uint, NULL, 0400);
#include "audit-pages.inc"
""")
    def add(before, code):
        nonlocal s
        s = replace(s, before, code + "\n\t" + before)

    add("r1_bio = r1bio_pool_alloc(gfp_flags, pi);", "book[B_attempts]++;")
    add("r1_bio->master_bio = NULL;\n\n\treturn r1_bio;", "book[B_built]++;")
    s = replace(s, "struct resync_pages *rp = NULL;", "struct resync_pages *rp = NULL;\n\tbook[B_destroyed]++;")
    add("mempool_free(r1_bio, &conf->r1buf_pool);", "book[B_returned]++;")
    add("err = mempool_init(&conf->r1buf_pool", """memset(book, 0, sizeof(book));
	book[B_cycle] = ++generation;
	book[B_private] = test_bit(MD_RECOVERY_REQUESTED, &conf->mddev->recovery);
	book[B_floor] = ~0U;""")
    s = replace(s, """if (!err && raid1_check_reuse(conf->mddev))
		mempool_resize(&conf->r1buf_pool, buffs + RESYNC_DEPTH);""", """if (!err && raid1_check_reuse(conf->mddev)) {
		if (inj == 1)
			book[B_fault]++;
		else
			mempool_resize(&conf->r1buf_pool, buffs + RESYNC_DEPTH);
	}
	book[B_initial] = conf->r1buf_pool.curr_nr;""")
    add("if (!r1bio)\n\t\tr1bio = mempool_alloc(&conf->r1buf_pool", """book[B_taken]++;
	if (r1bio) {
		book[B_fast]++;
		if (book[B_floor] > conf->r1buf_pool.curr_nr)
			book[B_floor] = conf->r1buf_pool.curr_nr;
	}""")
    s = replace(s, "mempool_exit(&conf->r1buf_pool);", "mempool_exit(&conf->r1buf_pool);\n\tbook[B_closed]++;")
    (md / "raid1.c").write_text(s)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
