"""Supplementary order-4 allocation only, keep C4 and 16 4K pages per slot."""
from pathlib import Path
import sys
md=Path(sys.argv[1])/"drivers/md"
p=md/"raid1.c"
s=p.read_text().replace("ac[14]","ac[20]")
s=s.replace('#include "pool-pages.inc"',r'''static bool usefol;
static unsigned int folmode;
module_param(folmode, uint, 0600);
#include "pool-pages.inc"''')
s=s.replace("memset(ac, 0, sizeof(ac));","memset(ac, 0, sizeof(ac));\n\t\tusefol = labactive(conf->mddev) && folmode;")
s=s.replace("mempool_exit(&conf->r1buf_pool);","mempool_exit(&conf->r1buf_pool);\n\tusefol = false;")
s=s.replace("labpool == 3 ? 8 : 32","labpool == 4 ? 4 : (labpool == 3 ? 8 : 32)").replace("labpool == 2 || labpool == 3","labpool == 2 || labpool == 3 || labpool == 4")
s=s.replace("ac[10]++;", "ac[10]++;\n\tac[19] += READ_ONCE(conf->r1buf_pool.curr_nr) <= 32;")
p.write_text(s)
p=md/"pool-pages.inc"
s=p.read_text()
s=s.replace("struct resync_pages {","struct resync_pages {\n\tstruct folio *large;")
def inject(key,snip):
    global s
    pos=s.index("{",s.index(key))+1
    s=s[:pos]+"\n"+snip+s[pos:]
inject("int resync_alloc_pages",r'''	int k;
	rp->large = NULL;
	if (usefol) {
		ac[14]++;
		if (folmode == 2 && !(ac[14] % 2))
			ac[18]++;
		else
			rp->large = folio_alloc((gfp_flags & ~(__GFP_DIRECT_RECLAIM |
					__GFP_IO | __GFP_NOFAIL | __GFP_RETRY_MAYFAIL)) |
					__GFP_NORETRY | __GFP_NOWARN, 4);
		if (rp->large) {
			ac[15]++;
			for (k = 0; k < RESYNC_PAGES; k++)
				rp->pages[k] = folio_page(rp->large, k);
			return 0;
		}
		ac[16]++;
	}''')
inject("void resync_get_all_pages",r'''	if (rp->large) {
		folio_get(rp->large);
		return;
	}''')
inject("void resync_free_pages",r'''	if (rp->large) {
		folio_put(rp->large);
		ac[17]++;
		return;
	}''')
p.write_text(s)
