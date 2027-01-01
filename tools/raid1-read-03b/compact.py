"""Small alternative. Use the same step function in production and the guest."""
from pathlib import Path
import sys
from apply import HERE, old, sub

def render(text, trial=False):
    key = 'static unsigned long ractl_max_pages('
    inc = (HERE/'compact.inc').read_text()+'\n'
    text = sub(text,'ra->prev_pos = -1;', 'ra->seq_pages = 0;\n\tra->prev_pos = -1;')
    if trial:
        text=old['render'](text,True)
        text=sub(text,'a[0] != V3_ADAPTIVE &&','a[0] != 8 && a[0] != V3_ADAPTIVE &&')
        text=sub(text, 'if (do_forced_ra) {', '''if (do_forced_ra) {
		if (unlikely(READ_ONCE(v3_mode) == 8))
			v3_select(ractl, false, false, req_count);''')
        label='static noinline u32 v3_select('
        text=sub(text,label,inc+label)
        # Keep the stock 03 counter ABI. Only step, small and sync are observed.
        return sub(text,'\tv3_hits++;','''	v3_hits++;
	if (v3_mode == 8) {
		step = rr_step(rac, req, expected);
		v3_stat.small += step == 64;
		v3_stat.sync += !async;
		v3_stat.unexpected += async && !expected;
		v3_breaks += !expected;
		goto done;
	}''')
    text=sub(text,key,inc+key)
    text=sub(text,'\t/* be dumb */','''	if (READ_ONCE(ra->seq_pages))
		rr_step(ractl, req_count, false);

	/* be dumb */''')
    text=sub(text,'pgoff_t expected, start;', 'pgoff_t expected, start;\n\tunsigned int step;')
    return sub(text,'\tif (index == expected) {','''	step = rr_step(ractl, req_count, !order && index == expected);
	if (step) {
		ractl->_index = index + 32;
		ra->start = index + step;
		do_page_cache_ra(ractl, step, 32);
		return;
	}
	if (index == expected) {''')

if __name__=='__main__':
    base=Path(sys.argv[1])
    path=base/'source/mm/readahead.c'
    assert path.is_file() and not path.is_symlink() and path.stat().st_nlink==1
    assert sys.argv[2] in ('trial','production')
    path.write_text(render((base/'original.c').read_text(),sys.argv[2]=='trial'))
