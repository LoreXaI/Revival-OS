# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic source only for the existing PIPELINE-01 ARM926 guest."""
import sys
from pathlib import Path
from unittest.mock import patch
from pipeline01.arm import build,guest
from align01.arm import shorter, instrument, require
from align01.cache import fixed

HERE=Path(__file__).parent
def sub(s,old,new,n=1):
    require(s.count(old)==n,old)
    return s.replace(old,new)

def trace(src,variant):
    {'G':instrument,'W':shorter,'E':fixed}[variant](src)
    path=src/'mm/filemap.c'
    s=path.read_text()
    point='static int filemap_get_pages('
    s=sub(s,point,'''extern void align_mark(struct address_space *, struct file_ra_state *, char,
                       unsigned long, unsigned long);
'''+point)
    point='pgoff_t index = iocb->ki_pos >> PAGE_SHIFT;'
    i=s.index(point,s.index('static int filemap_get_pages('))
    i=s.index('\n\n',i)
    s=s[:i]+"\n\talign_mark(mapping, ra, need_uptodate ? 'P' : 'B', index, count >> PAGE_SHIFT);"+s[i:]
    path.write_text(s)
    path=src/'mm/readahead.c'
    s=path.read_text()
    point='void\nfile_ra_state_init('
    s=sub(s,point,(HERE/'trace.h').read_text()+'\n\n'+point)
    s=sub(s,'ra->prev_pos = -1;',"""ra->prev_pos = -1;
	align_mark(mapping, ra, 'I', 0, 0);""")
    a=s.index('void page_cache_sync_ra(')
    b=s.index('static_assert(PAGE_SIZE',a)
    c=s.index('void page_cache_async_ra(',b)
    sync,decision,async_=s[a:b],s[b:c],s[c:]
    def log(k,kind='async'):
        ra,req=('rac','req') if kind=='grow' else ('ractl','req_count')
        return f"align_mark({ra}->mapping, ra, '{k}', index, {req});"
    point='WRITE_ONCE(ra->grow_pages, 0);'
    sync=sub(sync,point,log('S')+'\n\t'+point)
    require(decision.count('\n\t\tgoto reset;')==3,'guards')
    for k in ('A','M','L'):
        decision=decision.replace('\n\t\tgoto reset;',"\n\t{\n\t\t"+log(k,'grow')+"\n\t\t\tgoto reset;\n\t}",1)
    point='WRITE_ONCE(ra->grow_pages, credit + 32);'
    decision=sub(decision,point,log('C','grow')+'\n\t\t'+point)
    point='if (credit == 4096)' if variant=='E' else 'return true;'
    decision=sub(decision,point,log('G','grow')+'\n\t'+point)
    point='if (order || index != expected) {'
    async_=sub(async_,point,point+'\n\t\t'+log('X'))
    point='reset:\n\tWRITE_ONCE(ra->grow_pages, 0);'
    async_=sub(async_,point,'reset:\n\t'+log('U')+'\n\tWRITE_ONCE(ra->grow_pages, 0);')
    path.write_text(s[:a]+sync+decision+async_)

def boot(root,out,shift):
    # Hold mount, rsize, work set and generator fixed. Compare two vs one worker.
    do=guest.DOSES.replace('    /mnt/probe "$@"','''    echo 1 > /proc/align_trace
    /mnt/probe "$@"
    cat /proc/align_trace''')
    do=do.replace('for kind in local drain queue;', 'for kind in local drain;')
    do+='''
one_pair() {
    echo "THREADS $(cat "$ctrl/threads")"
    run_dose nfs 128
    grep 'READ:' /proc/self/mountstats
    run_dose nfs 256
    grep 'READ:' /proc/self/mountstats
}
'''
    old=guest.sp.run
    def launch(*args,**kw):
        file=kw['cwd']/'services.sh'
        text=file.read_text()
        ix=text.index('cat "$ctrl/filecache"')
        start=text.index('run_dose nfs 128',ix)
        end=text.index('cat "$ctrl/filecache"',start)
        file.write_text(text[:start]+'''one_pair
echo 1 > "$ctrl/threads"
one_pair
echo 2 > "$ctrl/threads"
one_pair
'''+text[end:])
        return old(*args,**kw)
    with patch.object(guest,'DOSES',do),patch.object(guest.sp,'run',launch):
        guest.run(root,out,out/f'run{shift}',0,shift)

if __name__=='__main__':
    cmd,r,d,arg=sys.argv[1:]
    root,out=Path(r),Path(d)
    if cmd=='build':
        with patch.object(build,'patch',lambda s:trace(s,arg)):
            build.build(root,out)
    elif cmd=='boot':
        boot(root,out,int(arg))
    else:
        raise ValueError(cmd)
