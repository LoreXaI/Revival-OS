"""Static ARM comparison. H3 object flags, no link, boot, setter or ABI."""
import difflib
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def once(s, a, b):
    if s.count(a) != 1:
        raise ValueError(a)
    return s.replace(a,b)

def instrument(s):
    # Dummy, disabled private control. Only for quantifying the reader.
    s = once(s, 'static unsigned long ractl_max_pages(',
        '''#include <linux/major.h>
static unsigned long test_md0_limit __read_mostly = ULONG_MAX;

static unsigned long ractl_max_pages(''')
    s = once(s, 'unsigned long req_size)\n{\n\tstruct backing_dev_info *bdi',
                'unsigned long req_size, bool *restricted)\n{\n\tstruct backing_dev_info *bdi')
    s = once(s, 'unsigned long max_pages = ractl->ra->ra_pages;',
        '''unsigned long max_pages = ractl->ra->ra_pages;
	unsigned long cap = READ_ONCE(test_md0_limit);

	*restricted = cap != ULONG_MAX && ractl->file &&
		S_ISREG(ractl->mapping->host->i_mode) &&
		ractl->mapping->host->i_sb->s_dev == MKDEV(MD_MAJOR, 0);
	if (*restricted) {
		if (!cap)
			return 0;
		max_pages = min(max_pages, cap);
	}''')
    s = once(s,'bool do_forced_ra =','bool restricted;\n\tbool do_forced_ra =')
    s = once(s,'pgoff_t expected, start;', 'pgoff_t expected, start;\n\tbool restricted;')
    a,b,c=s.split('max_pages = ractl_max_pages(ractl, req_count);')
    call='max_pages = ractl_max_pages(ractl, req_count, &restricted);'
    s=a+call+'''
	if (!max_pages) {
		if (ractl->file)
			force_page_cache_ra(ractl, 1);
		return;
	}'''+b+call+'''
	if (!max_pages)
		return;'''+c
    tag='ra->size = max(ra->size, get_next_ra_size(ra, max_pages));'
    return once(s,tag,tag+'''
		if (restricted && !order && req_count <= max_pages &&
		    ra->size > max_pages)
			ra->size = max_pages;''')

def main(obj,src,out):
    saved=obj/'mm/.readahead.o.cmd'
    origin=src/'mm/readahead.c'
    assert digest(origin)=='415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147'
    assert digest(obj/'mm/readahead.o')=='56139cce6517fdd6f5fd02f78ae05da04a8c3afb7ae0518223963d14cbe696d4'
    out.mkdir(mode=0o700)
    line=saved.read_text().splitlines()[0].split(' := ')[1]
    command=shlex.split(line.replace(str((obj/'source').resolve()),str(src)))
    command[1:1]=['-I./arch/arm/include','-I./include']
    assert command[-2:] == ['mm/readahead.o',str(origin)]
    cross=command[0].removesuffix('gcc')
    text=origin.read_text()
    cap=instrument(text)
    result={'input':digest(origin),'flags':digest(saved),'reference':digest(obj/'mm/readahead.o')}
    patch=out/'cap.diff'
    patch.write_text(''.join(difflib.unified_diff(text.splitlines(True),cap.splitlines(True),
                     'a/mm/readahead.c','b/mm/readahead.c')))
    for name,source in [('ref',text),('cap',cap)]:
        path=out/name
        (path/'mm').mkdir(parents=True)
        for folder in ('include','arch/arm/include'):
            shutil.copytree(obj/folder,path/folder)
        f=path/'mm/readahead.c'
        f.write_text(source)
        subprocess.run(command[:-1]+['mm/readahead.c'],cwd=path,check=True)
        binary=f.with_suffix('.o')
        def dump(tool,*args):
            return subprocess.check_output([cross+tool,*args,binary],text=True)
        listing=dump('objdump','-dr')
        (path/'code.txt').write_text(listing)
        symbols={}
        for row in dump('nm','-S').splitlines():
            item=row.split()
            if len(item)==4 and ('ractl_max_pages' in row or 'page_cache_sync_ra' in row or
                    'page_cache_async_ra' in row or 'test_md0_limit' in row) and item[2] in 'tTdDbBrR' and not item[-1].startswith('__'):
                symbols[item[-1]]=int(item[1],16)
        result[name]=dict(object=digest(binary),symbols_bytes=symbols,
                          text_data_bss=list(map(int,dump('size').splitlines()[1].split()[:3])))
    if result['ref']['object']!=result['reference']:
        raise ValueError(result)
    (out/'arm.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(result)

if __name__=='__main__':
    main(*(Path(x).resolve() for x in sys.argv[1:]))
