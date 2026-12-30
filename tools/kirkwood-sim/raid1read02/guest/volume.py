"""Generate the volume-only test from the READ-01 watched UP guest.
No ABI is exported in a release kernel. Commands belong to the fixture.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'mm/readahead.c'
s=p.read_text()
def sub(a,b):
    global s
    if s.count(a)!=1: raise ValueError(a)
    s=s.replace(a,b)
tag='static unsigned long ractl_max_pages('
sub(tag,Path(__file__).with_name('volume.inc').read_text()+'\n'+tag)
sub('value != 1 && value != 128 &&',
    'value != 1 && value != 128 && value != 10128 && value != 20000 && value != 20128 && value != 30001 && value != 30002 && value != 30003 && value != 11024 &&')
sub('if (READ_ONCE(watching) && experiment) {',
    'if (READ_ONCE(watching) && experiment && experiment < 10000) {')
sub('if (req_size > max_pages && bdi->io_pages > max_pages)',
    '''if (READ_ONCE(watching) && experiment >= 30001 &&
	    ractl->file && S_ISREG(ractl->mapping->host->i_mode) &&
	    ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0)) {
		unsigned long live = READ_ONCE(bdi->ra_pages);

		attempts++;
		if (!live)
			return 0;
		/* LIVE is a counterexample, never a deployment option. */
		if (experiment == 30003 && attempts == 1) {
			extern void rd_guest_shrink(struct file_ra_state *ra);
			rd_guest_shrink(ractl->ra);
			max_pages = ractl->ra->ra_pages;
		}
		if (experiment == 30002)
			max_pages = live;
		else
			max_pages = min(max_pages, live);
	} else if (READ_ONCE(watching) && experiment >= 10000 &&
	    rr_volume_ok(ractl, max_pages)) {
		attempts++;
		if (experiment == 20000)
			return 0;
		if (experiment == 11024) {
			max_pages = 256;
			grants++;
		}
	}
	if (req_size > max_pages && bdi->io_pages > max_pages)''')
tag='max_pages = ractl_max_pages(ractl, req_count);'
assert s.count(tag)==2
a,b,c=s.split(tag)
s=a+tag+'''
	if (!max_pages) {
		if (ractl->file)
			force_page_cache_ra(ractl, 1);
		return;
	}'''+b+tag+'''
	if (!max_pages)
		return;'''+c
tag='ra->size = max(ra->size, get_next_ra_size(ra, max_pages));'
sub(tag,tag+'''
		if (READ_ONCE(watching) && experiment >= 30001 && !order &&
		    ractl->file && S_ISREG(ractl->mapping->host->i_mode) &&
		    ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
		    req_count <= max_pages && ra->size > max_pages) {
			ra->size = max_pages;
			scans++;
		}
		if (READ_ONCE(watching) && experiment == 20128 && !order &&
		    req_count <= max_pages && ra->size > max_pages &&
		    rr_volume_ok(ractl, ra->ra_pages)) {
			ra->size = max_pages;
			scans++;
		}''')
fm=p.with_name('filemap.c')
source=fm.read_text()
tag='static void shrink_readahead_size_eio(struct file_ra_state *ra)'
assert source.count(tag)==1
at=source.index('\n}',source.index(tag))+2
fm.write_text(source[:at]+'''
void rd_guest_shrink(struct file_ra_state *ra);
void rd_guest_shrink(struct file_ra_state *ra)
{
	shrink_readahead_size_eio(ra);
}
'''+source[at:])
p.write_text(s)
