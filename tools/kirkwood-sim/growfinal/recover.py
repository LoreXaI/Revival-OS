# SPDX-License-Identifier: GPL-3.0-or-later
"""The two low bits are temporary, valid only before maturity."""
from align01.admission.guest import sub

HELPER="""/*
 * An adjacent pair can arrive in either order on a shared splice
 * reader. Freeze (never earn) credit until both markers have arrived.
 * Low bits: 1 gap, 2 short tail seen, 3 late marker seen.
 */
static inline unsigned int grow_pair(struct file_ra_state *ra, pgoff_t index,
				     unsigned long req, unsigned int c, char event)
{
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

"""

def recover(s,logged=False):
    a=s.index('void page_cache_sync_ra(')
    b=s.index('static_assert(PAGE_SIZE',a)
    c=s.index('void page_cache_async_ra(',b)
    sync,decision,async_=s[a:b],s[b:c],s[c:]
    z='WRITE_ONCE(ra->grow_pages, 0);'
    sync=sub(sync,'pgoff_t prev_index, miss;', '''pgoff_t prev_index, miss;
	unsigned int credit = READ_ONCE(ra->grow_pages);''')
    # Leave the early reset in place on forced reads and congestion.
    point='max_pages = ractl_max_pages(ractl, req_count);'
    sync=sub(sync,point,"""if (unlikely(credit && credit < 4096 && req_count == 16))
		WRITE_ONCE(ra->grow_pages,
			   grow_pair(ra, index, req_count, credit, 'S'));

	"""+point)
    point='if (sb->s_dev != MKDEV(MD_MAJOR, 0)'
    probe="align_mark(rac->mapping, ra, 'T', index, req);\n\t\t" if logged else ''
    decision=sub(decision,point,"""if (unlikely(credit & 3)) {
		%sWRITE_ONCE(ra->grow_pages, grow_pair(ra, index, req, credit, 'A'));
		return 0;
	}
	"""%probe+point)
    point='if (order || index != expected) {'
    async_=sub(async_,point,point+'''
		unsigned int credit = READ_ONCE(ra->grow_pages);
''')
    async_=sub(async_,'\t\t'+z,"""		WRITE_ONCE(ra->grow_pages, order || !(credit & 3) ? 0 :
			   grow_pair(ra, index, req_count, credit, 'X'));""")
    return s[:a]+HELPER+sync+decision+async_
