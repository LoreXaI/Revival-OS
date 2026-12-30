"""Generate one reversible diff from the attested 6.12.119 source."""
from pathlib import Path
import difflib
from hashlib import sha256
import sys


def patch(path):
    raw = (path/'mm/readahead.c').read_bytes()
    if sha256(raw).hexdigest() != '415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147':
        raise ValueError('mm/readahead.c')
    original = raw.decode()
    s = original
    def sub(a,b):
        nonlocal s
        if s.count(a)!=1:
            raise ValueError(a)
        s=s.replace(a,b)
    tag='static unsigned long ractl_max_pages('
    sub(tag,Path(__file__).with_name('ra.inc').read_text()+'\n'+tag)
    sub('unsigned long req_size)\n{\n\tstruct backing_dev_info *bdi',
        'unsigned long req_size, u32 mode)\n{\n\tstruct backing_dev_info *bdi')
    tag='unsigned long max_pages = ractl->ra->ra_pages;'
    sub(tag,tag+'''

	if (mode == V3_CAP128 || mode == V3_CAP256)
		max_pages = min(max_pages, (unsigned long)mode / 4);''')
    sub('pgoff_t prev_index, miss;', 'pgoff_t prev_index, miss;\n\tu32 mode = 0;')
    sub('pgoff_t expected, start;', 'pgoff_t expected, start;\n\tu32 mode = 0;')
    tag='max_pages = ractl_max_pages(ractl, req_count);'
    a,b,c=s.split(tag)
    s=a+'''if (unlikely(READ_ONCE(v3_mode)))
		mode = v3_select(ractl, false, req_count);
	if (mode == V3_PAUSE) {
		force_page_cache_ra(ractl, 1);
		return;
	}
	max_pages = ractl_max_pages(ractl, req_count, mode);'''+b+c
    sub('if (index == expected) {','''if (unlikely(READ_ONCE(v3_mode)))
		mode = v3_select(ractl, !order && index == expected, req_count);
	if (mode == V3_PAUSE)
		return;
	if (mode == V3_GROW) {
		/* Keep only the last native 128 KiB as the next window.
		 * Never persist a 1 MiB size after the controller exits. */
		ractl->_index = index + 32;
		ra->start = index + 256;
		do_page_cache_ra(ractl, 256, 32);
		return;
	}
	max_pages = ractl_max_pages(ractl, req_count, mode);
	if (index == expected) {''')
    tag='ra->size = max(ra->size, get_next_ra_size(ra, max_pages));'
    sub(tag,tag+'''
		if (mode && !order && req_count <= max_pages &&
		    ra->size > max_pages)
			ra->size = max_pages;''')
    s=s.replace('\n\t\n\t/*\n\t * It\'s the expected','\n\t/*\n\t * It\'s the expected')
    return ''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),
                                       'a/mm/readahead.c','b/mm/readahead.c'))


if __name__ == '__main__':
    print(patch(Path(sys.argv[1])),end='')
