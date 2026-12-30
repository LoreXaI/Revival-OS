"""Instrument the existing READ-01 observer, synthetic UP only."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'mm/readahead.c'
s=p.read_text()
def replace(a,b):
    global s
    if s.count(a)!=1: raise ValueError(a)
    s=s.replace(a,b)
replace('static bool watching;', '''static bool watching;
static unsigned int experiment, attempts, grants, first_idx, scans;''')
replace('WRITE_ONCE(watching, false);\n\tmemset(&rd', '''unsigned int value;
	if (kstrtouint_from_user(p,n,10,&value) ||
	    (value != 1 && value != 128 && value != 512 && value != 1024 && value != 8192))
		return -EINVAL;
	WRITE_ONCE(watching, false);
	experiment = value == 1 ? 0 : value;
	attempts = grants = first_idx = scans = 0;
	memset(&rd''')
replace('seq_printf(m, "TRACE', '''seq_printf(m, "GROW %u %u %u %u %u\\n",
		   experiment, attempts, grants, first_idx, scans);
	seq_printf(m, "TRACE''')
tag='void page_cache_async_ra('
policy=Path(__file__).with_name('policy.inc').read_text()
if sys.argv[2:]==['initial']:
    policy=policy[:policy.index('\t\t/* Rate-limit')] + policy[policy.index('\t\trcu_read_lock();'):]
    policy=policy.replace('index - 1, history + 1','index, history').replace('miss <= history','miss < history')
    s=s.replace('value != 1 && value != 128 &&','value != 1 &&')
policy=policy.replace('miss = page_cache_prev_miss','scans++;\n\t\tmiss = page_cache_prev_miss')
replace(tag,policy+'\n'+tag)
replace('if (index == expected) {','''if (index == expected) {
		if (READ_ONCE(watching) && experiment) {
			unsigned long limit;
			attempts++;
			limit = stream_limit(ractl, index, max_pages, experiment);
			if (limit > max_pages) {
				if (!grants++)
					first_idx = index;
				max_pages = limit;
			}
		}''')
if sys.argv[2:]!=['initial']:
    replace('ra->size = max(ra->size, get_next_ra_size(ra, max_pages));','''ra->size = max(ra->size, get_next_ra_size(ra, max_pages));
		/* Guest-only explicit contraction at an expected marker. */
		if (READ_ONCE(watching) && experiment == 128 && !order &&
		    ractl->file && S_ISREG(ractl->mapping->host->i_mode) &&
		    ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
		    ra->ra_pages == 32 && req_count <= 32)
			ra->size = min(ra->size, 32U);''')
p.write_text(s)
