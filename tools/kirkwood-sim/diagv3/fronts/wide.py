"""Guest-only sensitivity, 1/2/4/8 MiB. No new target interface."""
from pathlib import Path
import sys
import interguest as ig

ARMS=[(128,rr,"stream",j,n) for n in (256,512,1024,2048)
      for j,rr in ((0,0),(3,0),(4,0),(0,4096))]

def delta(s):
    # Snapshot one length for admission, logical advance, marker and I/O.
    for a,b in [
        ('static unsigned int v3_order;', '''static unsigned int v3_order;
static unsigned int v3_length = 256;
module_param(v3_length, uint, 0600);
static unsigned int v3_span(void)
{
	unsigned int n = READ_ONCE(v3_length);

	return n == 512 || n == 1024 || n == 2048 ? n : 256;
}'''),
        ('v3_submit(struct readahead_control *rac)','v3_submit(struct readahead_control *rac, u32 span)'),
        ('do_page_cache_ra(rac, 256, 32);','do_page_cache_ra(rac, span, 32);'),
        ('base + 64 * part','base + (span / 4) * part'),
        ('&piece, 64,','&piece, span / 4,'),
        ('at + 64)','at + span / 4)'),
        ('bool expected,','bool expected, u32 span,'),
        ('v3_select(ractl, false,','v3_select(ractl, false, 256,'),
        ('(loff_t)idx + 288','(loff_t)idx + 32 + span'),
        ('v3_next = idx + 256;','v3_next = idx + span;'),
        ('u32 mode = 0;\n\tunsigned int order = folio_order(folio);','u32 mode = 0, span = 256;\n\tunsigned int order = folio_order(folio);'),
        ('if (unlikely(READ_ONCE(v3_mode)))\n\t\tmode = v3_select(ractl, !order && index == expected, req_count);',
         'if (unlikely(READ_ONCE(v3_mode))) {\n\t\tspan = v3_span();\n\t\tmode = v3_select(ractl, !order && index == expected, span, req_count);\n\t}'),
        ('ra->start = index + 256;', 'ra->start = index + span;'),
        ('v3_submit(ractl);','v3_submit(ractl, span);')]:
        if s.count(a)!=1:
            raise ValueError(a)
        s=s.replace(a,b)
    return s

def generate(work,reverse,fixture):
    ig.MATRIX=[tuple(row[:4]) for row in ARMS]
    ig.generate(work,reverse,fixture)
    p=work/'guest.sh'
    s=p.read_text().replace('order=/sys','length=/sys/module/readahead/parameters/v3_length\norder=/sys')
    s=s.replace('    echo "$5"', '    echo "$6" > "$length"\n    grep -qx "$6" "$length"\n    echo "$5"')
    s=s.replace('    echo "ORDER $5"', '    echo "SPAN $6"\n    echo "ORDER $5"')
    s=s.replace('    echo 0 > "$order"','    echo 256 > "$length"\n    grep -qx 256 "$length"\n    echo 0 > "$order"')
    for i,(md,rr,mode,j,n) in enumerate(ARMS):
        key=f'run_one {md} {rr} {mode} {i} {j}\n'
        if s.count(key)!=1:
            raise ValueError(key)
        s=s.replace(key,key[:-1]+f' {n}\n')
    p.write_text(s)

if __name__=='__main__':
    import os
    import subprocess as sp
    os.umask(0o077)
    work=Path(sys.argv[1]).absolute()
    generate(work,int(sys.argv[2]),'quiet-regular')
    sp.run([sys.executable,'-B',work/'guest.py',*sys.argv[3:],work/'run'],check=True)
