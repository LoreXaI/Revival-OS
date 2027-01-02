# SPDX-License-Identifier: GPL-3.0-or-later
"""One adjacent transposition before maturity. No change in the submitted window."""
from pathlib import Path
import sys
import json
from unittest.mock import patch
from .guest import sub,trace,build
from align01.arm import phase,advance
from align01.withdraw import realign

HELPER=r'''/* Before maturity, freeze credit for one adjacent pair. No credit
 * earned for the gap, the tail marker or the late marker. The two
 * low bits encode pending (1), tail seen (2), late seen (3).
 */
static noinline unsigned int grow_pair(struct file_ra_state *ra, pgoff_t index,
			      unsigned long req, char event)
{
	unsigned int c = READ_ONCE(ra->grow_pages);
	unsigned int tag = c & 3;
	pgoff_t prev = (u64)ra->prev_pos >> PAGE_SHIFT;
	pgoff_t start = ra->start;

	if (!c || c >= 4096 || ra->size != 32 || ra->ra_pages != 32)
		return 0;
	if (event == 'S' && !tag && req == 16 && ra->async_size == 32 &&
	    prev == start && index > start && index - start == 32)
		return c | 1;
	if (event == 'A' && req == 1 && ra->async_size == 1 &&
	    index > start && index - start == 31 && prev == start + 16)
		return tag == 1 ? c + 1 : tag == 3 ? c - 3 : 0;
	if (event == 'X' && req == 16 && start > index) {
		if (tag == 1 && ra->async_size == 1 && start - index == 32 && prev == index)
			return c + 2;
		if (tag == 2 && ra->async_size == 32 && start - index == 64 && prev == start)
			return c - 2;
	}
	return 0;
}

'''

def pair(s,logged=False):
    a=s.index('void page_cache_sync_ra(')
    b=s.index('static_assert(PAGE_SIZE',a)
    c=s.index('void page_cache_async_ra(',b)
    sync,decision,async_=s[a:b],s[b:c],s[c:]
    z='WRITE_ONCE(ra->grow_pages, 0);'
    sync=sub(sync,z,"WRITE_ONCE(ra->grow_pages, grow_pair(ra, index, req_count, 'S'));")
    # Keep all native eligibility checks after a completed pair. If another
    # expected event arrives while pending, drop the sequence without growing.
    point='if (sb->s_dev != MKDEV(MD_MAJOR, 0)'
    probe="align_mark(rac->mapping, ra, 'T', index, req);\n\t\t" if logged else ''
    decision=sub(decision,point,"""if (unlikely(credit & 3)) {
		%sWRITE_ONCE(ra->grow_pages, grow_pair(ra, index, req, 'A'));
		return false;
	}
	"""%probe+point)
    async_=sub(async_,'\t\t'+z,"""		WRITE_ONCE(ra->grow_pages, order ? 0 :
			   grow_pair(ra, index, req_count, 'X'));""")

    return s[:a]+HELPER+sync+decision+async_

def apply(src,kind):
    trace(src,kind)
    path=src/'mm/readahead.c'
    path.write_text(pair(path.read_text(),True))

if __name__=='__main__':
    mode,r,o,k=sys.argv[1:]
    root,out=Path(r),Path(o)
    if mode=='build':
        with patch.object(build,'patch',lambda s:apply(s,k)):
            build.build(root,out)
    elif mode=='object':
        old=(root/'src/mm/readahead.c').read_text()
        with patch.multiple(phase,OLD=old,NEW=pair(old if k=='G' else realign(advance(old)))):
            print(json.dumps(phase.build(root,out),indent=1,sort_keys=True))
    else:
        raise ValueError(mode)
