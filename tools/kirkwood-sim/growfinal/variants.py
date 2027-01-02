# SPDX-License-Identifier: GPL-3.0-or-later
"""Build standalone H3 deltas and trace only disposable ARM926 kernels."""
import json
from pathlib import Path
import sys
from unittest.mock import patch
from align01.admission import guest
from .recover import recover
from align01.admission.guest import sub
from pipeline01 import phase
from read04.first import require

MODES=('G512','G512-R','E256','E256-R')

def early(s):
    # f_ra describes only the last 32 pages of a native window.
    s=sub(s,'static noinline bool grow512(', 'static noinline unsigned int grow512(')
    s=sub(s,'((loff_t)index + 160)', '((loff_t)index + 192)')
    s=sub(s,'''	return true;

reset:
	WRITE_ONCE(ra->grow_pages, 0);
	return false;''','''	/* First grant follows 32 pages. A wide marker leaves 64. */
	if (credit == 4096) {
		WRITE_ONCE(ra->grow_pages, 4128);
		return 32;
	}
	return 64;

reset:
	/* On withdrawal the native path still advances by ra->size. */
	if (credit == 4128 && ra->start == index &&
	    ra->size == 32 && ra->async_size == 32)
		ra->start = index + 32;
	WRITE_ONCE(ra->grow_pages, 0);
	return 0;''')
    s=sub(s,'pgoff_t expected, start;', 'pgoff_t expected, start;\n\tunsigned int tail;')
    s=sub(s,'else if (grow512(ractl, req_count)) {','else if ((tail = grow512(ractl, req_count))) {')
    s=sub(s,'ractl->_index = index + 32;', 'ractl->_index = index + tail;')
    s=sub(s,'ra->start = index + 128;', 'ra->start = ractl->_index + 64;')
    return sub(s,'do_page_cache_ra(ractl, 128, 32);', 'do_page_cache_ra(ractl, 128, 64);')

def change(s,mode,logged=False):
    require(mode in MODES,'mode')
    if mode.startswith('E'):
        s=early(s)
    if mode.endswith('-R'):
        s=recover(s,logged)
    return s

def instrument(src,mode):
    guest.trace(src,'G')
    f=src/'mm/readahead.c'
    s=f.read_text()
    if mode.startswith('E'):
        log="\talign_mark(rac->mapping, ra, 'G', index, req);\n"
        s=sub(s,log,'')
        s=change(s,mode,True)
        s=sub(s,'\t/* First grant follows',log+'\t/* First grant follows')
    else:
        s=change(s,mode,True)
    # Force just the pressure predicate on the second wide decision in one
    # guest case. It cannot grant permissions or bypass other checks.
    s=sub(s,'static bool align_on;', 'static bool align_on, align_veto;')
    s=sub(s,'\talign_on = true;',"""	char mode;
	if (!n || get_user(mode, b))
		return -EFAULT;
	align_veto = mode == 'v';
	align_on = true;""")
    s=sub(s,'(nr_free_pages() < READ_ONCE(totalreserve_pages)',
          '(align_veto && index > 4128 && index < 4300) ||\n\t    (nr_free_pages() < READ_ONCE(totalreserve_pages)')
    f.write_text(s.replace('align_log[1024]','align_log[4096]'))

def objects(tree,out):
    old=(tree/'src/mm/readahead.c').read_text()
    rows={}
    for m in MODES:
        with patch.multiple(phase,OLD=old,NEW=change(old,m)):
            row=phase.build(tree,out/m)
        require(row['ref']['data']==row['phase']['data'] and row['ref']['bss']==row['phase']['bss'],'state')
        rows[m]=row
    return rows

if __name__=='__main__':
    cmd,r,o,*args=sys.argv[1:]
    root,out=Path(r),Path(o)
    if cmd=='build':
        with patch.object(guest.build,'patch',lambda s:instrument(s,args[0])):
            guest.build.build(root,out)
    elif cmd=='objects':
        out.mkdir()
        print(json.dumps(objects(root,out),indent=2,sort_keys=True))
    else:
        raise ValueError(cmd)
