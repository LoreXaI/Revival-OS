"""Install on top of watch.py only for the region and control tests."""
from pathlib import Path
import sys
md=Path(sys.argv[1])/'drivers/md/raid1.c'
s=md.read_text()
a='static unsigned int read_region_kb;'
b='return !!(r1_bio->sector & (kb << 1));'
assert s.count(a)==s.count(b)==1
md.write_text(s.replace(a,a+'''
static unsigned int region_decisions;
module_param(region_decisions, uint, 0400);''').replace(b,'region_decisions++;\n\t'+b))
