"""Separate, purely restrictive guest experiment with a constant volume BDI."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'mm/readahead.c'
s=p.read_text()
a=s.index('if (READ_ONCE(watching) && experiment >= 30001')
b=s.index('if (req_size > max_pages',a)
s=s[:a]+'''if (READ_ONCE(watching) && experiment >= 10000 &&
	    ractl->file && S_ISREG(ractl->mapping->host->i_mode) &&
	    ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0)) {
		unsigned int cmd = READ_ONCE(experiment);
		attempts++;
		if (cmd == 30003 && attempts == 1) {
			extern void rd_guest_shrink(struct file_ra_state *ra);
			rd_guest_shrink(ractl->ra);
			max_pages = ractl->ra->ra_pages;
		}
		if (cmd == 20000)
			return 0;
		if (cmd == 10128 || cmd == 20128)
			max_pages = min(max_pages, 32UL);
		if (cmd == 30001)
			max_pages = min(max_pages, 64UL);
	}
	'''+s[b:]
a=s.index('if (READ_ONCE(watching) && experiment >= 30001')
b=s.index('ra->async_size = ra->size;',a)
s=s[:a]+'''if (READ_ONCE(watching) && experiment >= 10000 && !order &&
		    ractl->file && S_ISREG(ractl->mapping->host->i_mode) &&
		    ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
		    req_count <= max_pages && ra->size > max_pages) {
			ra->size = max_pages;
			scans++;
		}
		'''+s[b:]
s=s[:s.index('/* Lab only. Use the existing synthetic volume')]+s[s.index('static unsigned long ractl_max_pages('):]
p.write_text(s)
