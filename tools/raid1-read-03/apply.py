"""Generate RAID1-READ-03 from the pinned 6.12.119 baseline."""
from pathlib import Path
import hashlib
import sys

HERE = Path(__file__).resolve().parent

def sub(s, a, b):
    if s.count(a) != 1:
        raise ValueError(a)
    return s.replace(a,b)

def render(text, adaptive):
    inc = (HERE / 'ra.inc').read_text()
    inc = sub(inc, '@ADAPTIVE@', (HERE/'adaptive.inc').read_text() if adaptive else '')
    if adaptive:
        inc = '#define REVIVAL_ADAPTIVE\n'+inc
    key = 'static unsigned long ractl_max_pages('
    text = sub(text,key,inc+'\n'+key)
    key = '\tmax_pages = ractl_max_pages(ractl, req_count);\n\tprev_index ='
    text = sub(text,key,'''	if (unlikely(READ_ONCE(v3_mode)))
		v3_select(ractl, false, false, req_count);
''' +key)
    key = '\tif (index == expected) {'
    return sub(text,key,'''	if (unlikely(READ_ONCE(v3_mode))) {
		u32 step = v3_select(ractl, true, !order && index == expected, req_count);

		if (step) {
			ractl->_index = index + 32;
			ra->start = index + step;
			do_page_cache_ra(ractl, step, 32);
			if (atomic_dec_and_test(&v3_active))
				wake_up_all(&v3_drain);
			return;
		}
	}
''' + key)

if __name__ == '__main__':
    root = Path(sys.argv[1])
    raw = (root/'original.c').read_bytes()
    if hashlib.sha256(raw).hexdigest() != '415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147':
        raise ValueError('baseline')
    ra = root/'src/mm/readahead.c'
    before = raw.decode()
    target = render(before, True)
    if not ra.is_file() or ra.is_symlink() or ra.stat().st_nlink != 1:
        raise ValueError('private source required')
    if ra.read_text() != target:
        ra.write_text(target)
    print(hashlib.sha256(target.encode()).hexdigest(), ra.name)
