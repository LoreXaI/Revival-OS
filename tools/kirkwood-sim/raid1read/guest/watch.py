"""Instrument only a disposable UP guest tree already patched with RR-LBA."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
def change(path, loc, text):
    p=root/path
    s=p.read_text()
    if s.count(loc)!=1: raise ValueError(loc)
    p.write_text(s.replace(loc,text))
ra='mm/readahead.c'
tag='/**\n * page_cache_ra_unbounded'
change(ra,tag,Path(__file__).with_suffix('.inc').read_text()+'\n'+tag)
a='filemap_invalidate_lock_shared(mapping);\n\tindex = mapping_align_index(mapping, index);'
change(ra,a,'rd_ra(ractl,nr_to_read,lookahead_size);\n\t'+a)
a='if (folio && !xa_is_value(folio)) {\n\t\t\t/*\n\t\t\t * Page already present?'
change(ra,a,a.split('\n')[0]+'''
			if (watching && S_ISREG(mapping->host->i_mode) &&
			    MAJOR(mapping->host->i_sb->s_dev) == MD_MAJOR)
				rd.found++;
			/*
			 * Page already present?''')
md='drivers/md/raid1.c'
a='static void raid1_end_read_request(struct bio *bio)'
change(md,a,'extern void rd_guest_event(int, int, bool);\n'+a)
a='/*\n\t * this branch is our \'one mirror IO has finished\' event handler:'
change(md,a,'rd_guest_event(r1_bio->read_disk,0,false);\n\t'+a)
a='submit_bio_noacct(read_bio);'
change(md,a,'rd_guest_event(r1_bio->read_disk,r1_bio->sectors,true);\n\t'+a)
