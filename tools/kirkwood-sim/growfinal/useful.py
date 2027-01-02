# SPDX-License-Identifier: GPL-3.0-or-later
"""Guest-only observation of requested data, BIO attribution, and wait path."""
from pathlib import Path
from unittest.mock import patch
import sys
from .native import MODES, NATIVE, test_kernel, guest, sub, require
from . import sustained
HERE=Path(__file__).parent

def probe(src,m):
    test_kernel(src,m)
    f=src/'mm/filemap.c'
    s=f.read_text()
    s=sub(s,'static int filemap_update_page(','''extern void useful_lookup(struct address_space *, unsigned long, struct folio_batch *);
extern void useful_lock(struct address_space *, unsigned long, u64);
static int filemap_update_page(''')
    p='folio_put_wait_locked(folio, TASK_KILLABLE);'
    s=sub(s,p,'''{
				unsigned long index=folio->index;
				u64 begin=ktime_get_ns();
				folio_put_wait_locked(folio, TASK_KILLABLE);
				useful_lock(mapping,index,ktime_get_ns()-begin);
			}''')
    p='\n\tfilemap_get_read_batch(mapping, index, last_index - 1, fbatch);'
    s=sub(s,p,p+'\n\tuseful_lookup(mapping,index,fbatch);')
    f.write_text(s)
    f=src/'fs/ext4/readpage.c'
    s=sub(f.read_text(),'#define PIPEBIO(b) do {', '''extern void useful_issue(struct inode *, struct readahead_control *, unsigned long, unsigned int);
#define PIPEBIO(b) do { \\
	useful_issue(inode,rac,(b)->bi_io_vec[0].bv_page->index,(b)->bi_iter.bi_size >> PAGE_SHIFT);''')
    f.write_text(s)
    f=src/'mm/readahead.c'
    s=sub(f.read_text(),'align_log[4096]','align_log[8192]')
    p='static bool align_on, align_veto;'
    s=sub(s,p,p+'\n'+(HERE/'use.h').read_text())
    s=sub(s,'if (!align_on || !m ||',"if (!align_on || kind == 'P' || kind == 'B' || !m ||")
    s=sub(s,'i_size_read(m->host) != (40U << 20)', 'i_size_read(m->host) != (272U << 20)')
    s=sub(s,'align_count = 0;', '''memset(origin,0,sizeof(origin));
	memset(first,0,sizeof(first));
	memset(ub,0,sizeof(ub));
	align_count = 0;''')
    s=sub(s,'align_on = false;', 'align_on = false;\n\tuseful_show(s);')
    p='if (folio && !xa_is_value(folio)) {'
    a=s.index(p,s.index('void page_cache_ra_unbounded'))
    s=s[:a]+s[a:].replace(p,p+'''
			if (relevant(mapping->host,index+i)) {
				ub[index+i>=117*256].skip++;
				ub[index+i>=117*256].skipped_marker+=i==mark;
			}''',1)
    p='if (!folio)\n\t\t\tbreak;\n\n\t\tret = filemap_add_folio'
    s=sub(s,p,'''if (!folio) {
			if (relevant(mapping->host,index+i))
				ub[index+i>=117*256].alloc++;
			break;
		}

		ret = filemap_add_folio''')
    p='ret = filemap_add_folio(mapping, folio, index + i, gfp_mask);'
    s=sub(s,p,p+'''
		if (ret == -ENOMEM && relevant(mapping->host,index+i))
			ub[index+i>=117*256].add++;''')
    if m in NATIVE:
        p='128 - GROW_TAIL);\n\t\t\tgoto readit;'
        s=sub(s,p,'''128 - GROW_TAIL);
			remember(ractl,true);
			ractl->_index=ra->start;
			page_cache_ra_order(ractl,ra,order);
			remember(ractl,false);
			return;''')
    else:
        p='do_page_cache_ra(ractl, 128, '+('32' if m=='G512' else '64')+');'
        s=sub(s,p,'remember(ractl,true);\n\t\t'+p+'\n\t\tremember(ractl,false);')
    f.write_text(s)

def run(r,out):
    old=sustained.sub
    def specialize(s,point,replacement):
        if point=="larger if suite == 'write'":
            folder=out/'use'
            services=folder/'services.sh'
            body=services.read_text().replace('dose disk 128','dose disk 512')
            a=body.index('for size in 128 256; do')
            b=body.index('umount /tmp/nfs-read',a)
            warm='    if test "$1" = exact; then dd if=/tmp/data/big of=/dev/null bs=1048576 count=21; fi'
            before=sub(body[:a],'    if test "$1-$2"',warm+'\n    if test "$1-$2"')
            services.write_text(before+'''dose exact 128
grep 'READ:' /proc/self/mountstats
dose long 128
grep 'READ:' /proc/self/mountstats
dose shed 128
grep 'READ:' /proc/self/mountstats
dose long 256
grep 'READ:' /proc/self/mountstats
'''+body[b:])
            c=folder/'probe.c'
            p='if (!(end%M)) edge[end/M]=now();'
            code=sub(c.read_text(),'buf[M/4]','buf[M/2]')
            code=sub(code,'chunk==M/4','chunk==M/4 || chunk==M/2')
            code=sub(code,'unsigned size=small ? 20 : 264;', 'unsigned size=small ? 20 : (net ? 264 : 2);')
            c.write_text(sub(code,p,'''if (!strcmp(argv[1],"shed") && !(end%(8*M)))
			CHECK(!posix_fadvise(fd,end-8*M,8*M,POSIX_FADV_DONTNEED));
		'''+p))
        return old(s,point,replacement)
    with patch.object(sustained,'sub',specialize):
        sustained.run(r,out,out/'use')

if __name__=='__main__':
    cmd,r,o,m=sys.argv[1:]
    require(m in MODES,'variant')
    root,out=Path(r),Path(o)/m
    if cmd=='build':
        with patch.object(guest.build,'patch',lambda s:probe(s,m)):
            guest.build.build(root,out)
    elif cmd=='run':
        run(root,out)
    else:
        raise ValueError(cmd)
