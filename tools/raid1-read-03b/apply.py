"""Generate READ-03B on the unmodified H3 readahead and file header."""
from pathlib import Path
import runpy
import hashlib
import sys

HERE = Path(__file__).resolve().parent
old = runpy.run_path(str(HERE.parent/'raid1-read-03/apply.py'))
sub = old['sub']

def header(text):
    text = sub(text, ''' * @async_size: Numer of pages that were/are not needed immediately
 *      and so were/are genuinely "ahead".  Start next readahead when
 *      the first of these pages is accessed.''', ''' * @async_size: Pages ahead. The first carries the next readahead marker.
 * @seq_pages: Credit for sequential reads (Revival H3, ARM EABI padding).''')
    return sub(text, 'unsigned int mmap_miss;', 'unsigned int mmap_miss;\n\tunsigned int seq_pages;')

def render(text, diagnostic=True, bounded=True, tolerant=True):
    call = (HERE/'call.inc').read_text()
    if diagnostic:
        text = old['render'](text,True)
        text = sub(text, 'a[0] != V3_ADAPTIVE &&', 'a[0] != 7 && a[0] != 5 && a[0] != 6 && a[0] != V3_ADAPTIVE &&')
        text = sub(text, '\tv3_hits++;', '''	if (v3_mode >= 5) {
		if (!expected) {
			v3_hits++;
			v3_breaks++;
			v3_stat.sync += !async;
			v3_stat.unexpected += async;
		}
		goto out;
	}
	v3_hits++;''')
        text = sub(text,'pgoff_t expected, start;', 'pgoff_t expected, start;\n\tu32 rr_trial = 0;')
        text = sub(text,'page_cache_ra_order(ractl, ra, order);','''page_cache_ra_order(ractl, ra, order);
	if (rr_trial && atomic_dec_and_test(&v3_active))
		wake_up_all(&v3_drain);''')
        call = sub(call,'@RECOVER@','READ_ONCE(v3_mode) == 7')
        decide = (HERE/'instrument.inc').read_text().rstrip()
    else:
        decide = '''			why = rr_decide(ractl, req_count, credit);
			if (why == RR_GO)
				max_pages = 128;'''
    key = 'static unsigned long ractl_max_pages('
    text = sub(text,key,(HERE/'native.inc').read_text()+'\n'+key)
    text = sub(text,'ra->prev_pos = -1;', 'ra->seq_pages = 0;\n\tra->prev_pos = -1;')
    if diagnostic:
        call = sub(call,'if (!order && ractl->file', 'if (!order && (READ_ONCE(v3_mode) >= 5 || READ_ONCE(ra->seq_pages)) &&\n\t\t    ractl->file')
    else:
        if tolerant:
            call = sub(call,'@RECOVER@','true')
        else:
            call = call.split('credit + 32 :')[0]+'credit + 32 : 0);\n\t\t}\n'
    call = sub(call,'credit + 32','(credit & ~RR_OWN) + 32')
    key = 'ra->start += ra->size;'
    text = sub(text,key,key+'\n'+sub(call,'@DECIDE@',decide).rstrip())
    key = 'ra->async_size = ra->size;\n\t\tgoto readit;'
    if diagnostic or bounded:
        flag = 'rr_trial >= 6' if diagnostic else 'max_pages == 128 && (READ_ONCE(ra->seq_pages) & RR_OWN)'
        text = sub(text,key,f'ra->async_size = {flag} ? 32 : ra->size;\n\t\tgoto readit;')
    # Account for the native standalone exits and the replacement windows
    # separately. The expected async path jumps over the second reset.
    text = sub(text, '@TOLERANT@', 'READ_ONCE(v3_mode) == 7' if diagnostic else str(tolerant).lower())
    for key in ('if (do_forced_ra) {', 'if (contig_count <= req_count) {'):
        text = sub(text, key,key+'\n\t\tif (READ_ONCE(ra->seq_pages))\n\t\t\trr_miss(ractl, true);')
    text = sub(text, 'if (!start || start - index > max_pages)\n\t\treturn;',
               """if (!start || start - index > max_pages) {
		if (READ_ONCE(ra->seq_pages))
			rr_miss(ractl, true);
		return;
	}""")
    reset = """	if (READ_ONCE(ra->seq_pages))
		rr_miss(ractl, false);
"""
    for order in ['0','order']:
        key = 'readit:\n\tractl->_index = ra->start;\n\tpage_cache_ra_order(ractl, ra, '+order+');'
        text = sub(text,key,('readit:\n'+reset+key[8:] if order=='0' else reset+key))
    return text

if __name__ == '__main__':
    base = Path(sys.argv[1])
    target = base/'source/mm/readahead.c'
    assert not target.is_symlink() and target.stat().st_nlink == 1
    if sys.argv[2] not in ('diag','native','bounded','near'):
        raise ValueError('unknown variant')
    s = render((base/'original.c').read_text(),sys.argv[2]=='diag',sys.argv[2]!='native',sys.argv[2]=='near')
    if target.read_text()!=s:
        target.write_text(s)
    print(hashlib.sha256(s.encode()).hexdigest())
