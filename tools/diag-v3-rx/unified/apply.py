"""Private GROW512-only overlay on a fresh RX2R source. No HR, TX or ext4 donor."""
import hashlib
from pathlib import Path
import sys


def digest(b):
    return hashlib.sha256(b).hexdigest()


def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old, new)


def render(src):
    pins = {
        'mm/readahead.c': '415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147',
        'mm/shmem.c': '641aa7076ba6c599471a77f4b811e0c7f8b0404cde9a9859449c5ceca7b2d2f4',
    }
    out = {}
    for rel, expected in pins.items():
        path = src / rel
        if path.is_symlink() or path.stat().st_nlink != 1 or digest(path.read_bytes()) != expected:
            raise ValueError(f'not a fresh private RX2R file: {path}')
        out[rel] = path.read_text()
    rx = out['mm/shmem.c']
    rx = replace(rx, 'static DEFINE_MUTEX(rx_ctl);', 'atomic_t revival_rxra_owner = ATOMIC_INIT(0);')
    rx = replace(rx, 'static bool rx_owned;\n', '')
    rx = replace(rx, '''	mutex_lock(&rx_ctl);
	if (rx_owned)
		ret = -EBUSY;
	else {
		rx_owned = true;''', '''	if (atomic_cmpxchg_acquire(&revival_rxra_owner, 0, 1))
		ret = -EBUSY;
	else {''')
    rx = replace(rx, '\tmutex_unlock(&rx_ctl);\n\treturn ret', '\treturn ret')
    rx = replace(rx, '\tmutex_lock(&rx_ctl);\n', '')
    rx = replace(rx, '\trx_owned = false;\n\tmutex_unlock(&rx_ctl);',
                 '\tatomic_set_release(&revival_rxra_owner, 0);')
    out['mm/shmem.c'] = rx

    ra = out['mm/readahead.c']
    inc = Path(__file__).with_name('grow.inc').read_text()
    anchor = 'static unsigned long ractl_max_pages('
    ra = replace(ra, anchor, inc + '\n' + anchor)
    anchor = '\tmax_pages = ractl_max_pages(ractl, req_count);\n\tprev_index ='
    ra = replace(ra, anchor, '''	if (unlikely(READ_ONCE(v3_mode)))
		v3_select(ractl, false, req_count);
''' + anchor)
    anchor = '\tif (index == expected) {'
    ra = replace(ra, anchor, '''	if (unlikely(READ_ONCE(v3_mode)) &&
	    v3_select(ractl, !order && index == expected, req_count)) {
		ractl->_index = index + 32;
		ra->start = index + 128;
		do_page_cache_ra(ractl, 128, 32);
		if (atomic_dec_and_test(&v3_active))
			wake_up_all(&v3_drain);
		return;
	}
''' + anchor)
    out['mm/readahead.c'] = ra
    return out


if __name__ == '__main__':
    source = Path(sys.argv[1])
    for name, text in render(source).items():
        (source / name).write_text(text)
        print(digest(text.encode()), name)
