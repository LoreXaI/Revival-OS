# SPDX-License-Identifier: GPL-3.0-or-later
"""Native window experiment. Production deltas are generated without the guest hooks."""
from pathlib import Path
from unittest.mock import patch
import sys
import subprocess as sp
import json
from difflib import unified_diff
from .variants import sub, guest, instrument, phase, require

NATIVE={'NG':32,'NE':64}
MODES=('G512','E256',*NATIVE)

def change(s,mode,log=False):
    tail=NATIVE[mode]
    start=s.index('/*\n * Revival H3, ARM EABI.')
    end=s.index('void page_cache_async_ra(',start)
    head=s[:start]
    shape=s[s.index('static noinline bool grow512(',start):end]
    # Keep every device and memory guard. Accept the first full native marker,
    # then represent the actual window (start, size, async_size).
    shape=shape[:shape.index('\tunsigned int credit')] + shape[shape.index('\n\tif (sb->s_dev'):]
    shape=shape[:shape.index(' ra->size != 32 ||')] + shape[shape.index('\n\t    index - '):]
    shape=shape[:shape.index('\t/* The first hit')] + shape[shape.index('\t/* Mounted whole'):]
    if log:
        for kind in 'AML':
            loc=shape.index('\n\t\t\tgoto reset;')
            shape=shape[:loc]+"""\n\t\t\treturn false;"""+shape[loc+len('\n\t\t\tgoto reset;'):]
        shape=shape.replace('\n\talign_mark(rac->mapping, ra, \'G\', index, req);','')
    shape=shape[:shape.index('\nreset:')].rstrip()+'\n}\n'
    shape=shape.replace('goto reset;', 'return false;').replace('index + 160','index + ra->async_size + 128')
    rest=s[end:]
    a=rest.index('\tif (order || index != expected)')
    b=rest.index('\t\t/*\n\t\t * In the case of MADV_HUGEPAGE',a)
    mark="""\t\t\talign_mark(ractl->mapping, ra, 'G', index, req_count);\n""" if log else ''
    emit="""\t\t\tPIPE01(ractl->mapping->host, "grow", index, ra->start, ra->start + 128 - GROW_TAIL);\n""" if log else ''
    rest=rest[:a]+'''	if (index == expected) {
		bool wide = ra->size == 128 && ra->async_size == GROW_TAIL;

		if (!order && (wide || (ra->size == 32 && ra->async_size == 32)) &&
		    grow512(ractl, req_count)) {
'''+mark+'''			ra->start += ra->size;
			ra->size = 128;
			ra->async_size = GROW_TAIL;
'''+emit+'''			goto readit;
		}
		ra->start += ra->size;
		/* Do not let max(old_size, next_size) prolong a withdrawn grant. */
		if (wide && ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0) &&
		    ractl->mapping->host->i_sb->s_magic == EXT4_SUPER_MAGIC) {
			ra->size = min(ra->ra_pages, 32U);
			ra->async_size = ra->size;
			goto readit;
		}
'''+rest[b:]
    rest=rest[:rest.index('\n\treturn;\n\nreset:')]+'\n}\n'+rest[rest.index('EXPORT_SYMBOL_GPL(page_cache_async_ra);'):]
    rest=rest.replace('goto reset;', 'return;')
    head=head.replace('\tWRITE_ONCE(ra->grow_pages, 0);\n\n','')
    head=head.replace('\tra->grow_pages = 0;\n','')
    if not log:
        require('grow_pages' not in head+shape+rest,'unused state')
    return head+'/* Extend the expected native marker only on Revival H3. */\nstatic_assert(PAGE_SIZE == 4096);\n#define GROW_TAIL '+str(tail)+'\n\n'+shape+'\n'+rest

def test_kernel(src,m):
    instrument(src,m if m not in NATIVE else 'G512')
    if m in NATIVE:
        f=src/'mm/readahead.c'
        s=change(f.read_text(),m,True)
        s=sub(s,'index > 4128 && index < 4300','index >= 128 && index < 192')
        f.write_text(s)

def undo(root,src,dest):
    old=root/'kernel/grow512-191/grow512.patch'
    for k in ('include/linux/fs.h','mm/readahead.c','mm/fadvise.c'):
        f=dest/k
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_bytes((src/k).read_bytes())
    sp.run(['patch','--silent','--batch','--reverse','--fuzz=0','-d',dest,'-p1','-i',old],check=True)

def diff(a,b,name):
    return ''.join(unified_diff((a/name).read_text().splitlines(True),b.splitlines(True),'a/'+name,'b/'+name))

def objects(root,d):
    tree=root/'out/lab-results/grow512-191/build/target2'
    src=tree/'src'
    d.mkdir()
    original=d/'linux'
    undo(root,src,original)
    old=(src/'mm/readahead.c').read_text()
    result={}
    for m in NATIVE:
        new=change(old,m)
        with patch.multiple(phase,OLD=old,NEW=new):
            row=phase.build(tree,d/m)
        row['full']=diff(original,new,'mm/readahead.c')
        row['delta']=''.join(diff(src,(original/k).read_text(),k) for k in ('include/linux/fs.h','mm/fadvise.c'))+row['patch']
        result[m]=row
    return result

if __name__=='__main__':
    cmd,r,o,*mode=sys.argv[1:]
    root,out=Path(r),Path(o)
    if cmd=='objects':
        print(json.dumps(objects(root,out),sort_keys=True,indent=2))
    elif cmd=='build':
        with patch.object(guest.build,'patch',lambda s:test_kernel(s,mode[0])):
            guest.build.build(root,out/mode[0])
    else:
        raise ValueError(cmd)
