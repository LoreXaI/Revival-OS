# SPDX-License-Identifier: GPL-3.0-or-later
"""Relocate the GROW512 ARM926 guest. Trace calls only in its scratch source."""
from pathlib import Path
import os
import shutil
import subprocess as sp
import sys
import json

from read04.mdcheck.replay import digest, require

# Limit observations to the 40 MiB test inode on the synthetic md0.
HOOK = r'''
#include <linux/major.h>
#include <linux/ktime.h>
#define PIPE01(ino, what, idx, a, b) do { \
	unsigned long __p = (idx); \
	if (__p >= 3968 && __p < 4864 && (ino)->i_sb->s_dev == MKDEV(MD_MAJOR, 0) && \
	    i_size_read(ino) == (40U << 20)) \
		pr_info("PLX %llu %s %lu %lu %lu\n", ktime_get_ns(), \
			what, __p, (unsigned long)(a), (unsigned long)(b)); \
} while (0)
'''
CALL = r'''
#define PIPEBIO(b) do { \
	PIPE01(inode, "bio", (b)->bi_io_vec[0].bv_page->index, \
		(b)->bi_iter.bi_size >> PAGE_SHIFT, (b)->bi_iter.bi_sector); \
	submit_bio(b); \
} while (0)
'''


def trace(src, name, pin, changes, extra=''):
    p = src/name
    require(p.parent.resolve()==p.parent and digest(p)==pin, name)
    code = p.read_text()
    for before, after, count in changes:
        require(code.count(before)==count, before)
        code = code.replace(before,after)
    i = code.index('\n',code.rindex('#include '))
    code = code[:i] + HOOK + extra + code[i:]
    # Never open a symlink target for writing.
    p.unlink()
    p.write_text(code)


def patch(src):
    trace(src, 'mm/filemap.c','2e04581da2ab2538601716d8262078a90b059d078dadf03c020caa22f0e7a3df',[
        ('err = filemap_readahead(iocb, filp, mapping, folio, last_index);',
         '''PIPE01(mapping->host, "marker", folio->index, folio_test_uptodate(folio), last_index - folio->index);
		err = filemap_readahead(iocb, filp, mapping, folio, last_index);''', 1),
        ('folio_put_wait_locked(folio, TASK_KILLABLE);',
         '''PIPE01(mapping->host, "wait", folio->index, folio_test_uptodate(folio), count);
			folio_put_wait_locked(folio, TASK_KILLABLE);''',1),
        ('already_read += copied;', '''if (!(folio->index % 16))
				PIPE01(mapping->host, "copy", folio->index, copied, iter->count);
			already_read += copied;''',1),
        ('n = splice_folio_into_pipe(pipe, folio, *ppos, n);',
         '''n = splice_folio_into_pipe(pipe, folio, *ppos, n);
			if (!(folio->index % 16))
				PIPE01(file_inode(in), "pipe", folio->index, n, len);''',1)])
    trace(src,'mm/readahead.c','24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def',[
        ('do_page_cache_ra(ractl, 128, 32);', '''PIPE01(ractl->mapping->host, "grow", index, ractl->_index, ra->start);
		do_page_cache_ra(ractl, 128, 32);''',1)])
    trace(src,'fs/ext4/readpage.c','5c345e68b4b9fb1b8852960e5bbad1b1cfafcdfb8558ffc3e205d073c9288176',[
        ('submit_bio(bio);','PIPEBIO(bio);',4),
        ('folio_end_read(fi.folio, bio->bi_status == 0);',
         '''do {
			if (!(fi.folio->index % 16))
				PIPE01(fi.folio->mapping->host, "end", fi.folio->index, bio->bi_status, 0);
			folio_end_read(fi.folio, bio->bi_status == 0);
		} while (0);''',1)],CALL)
    trace(src,'fs/splice.c','0aef06a997d9ca21904e2900850b3eb1edb7f28b9503255a90cef0acdbf6f9b5',[
        ('ret = actor(pipe, sd);','''ret = actor(pipe, sd);
		PIPE01(file_inode(in), "actor", prev_pos >> PAGE_SHIFT, ret, len);''',1)])


def build(root, dest, mode="ref"):
    orig = root/'out/lab-results/grow512-191/guest/trial'
    base = dest/'base'
    src = base/'source'
    obj = base/'kernel/obj'
    z = 'arch/arm/boot/zImage'
    require(digest(orig/'kernel/obj'/z)=='0d64f053b60d4ec41c6fe751160059cdb4d45d4c94583e50d93570242f4dd5c8', 'guest')
    require(digest(orig/'kernel/obj/.config')=='50f26a7e27e617bc6f9913e99f226516609c309c1306256485e9d561942123c0', 'config')
    base.mkdir(parents=True)
    (base/'kernel').mkdir()
    for path in ('source','kernel/obj'):
        sp.run(['cp','-a',orig/path,base/path], check=True)
    for f in obj.rglob('*'):
        if f.is_symlink():
            name = os.readlink(f)
            if name.startswith('/'):
                require(name.startswith(str(orig)+'/'), name)
                f.unlink()
                f.symlink_to(name.replace(str(orig),str(base)))
        elif f.name.endswith('.cmd') or f.name=='Makefile':
            raw = f.read_bytes()
            if str(orig).encode() in raw:
                st = f.stat()
                f.write_bytes(raw.replace(str(orig).encode(),str(base).encode()))
                os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    require((obj/'source').resolve()==src, 'relocation')
    patch(src)
    require(mode in ("ref","phase"), "variant")
    if mode == "phase":
        from pipeline01.phase import OLD, NEW
        ra = src/'mm/readahead.c'
        require(ra.read_text().count(OLD)==1, "delta")
        ra.write_text(ra.read_text().replace(OLD, NEW))
    cross = (obj/'drivers/md/.raid1.o.cmd').read_text().split()[2].removesuffix('gcc')
    os.environ.update(ARCH='arm', CROSS_COMPILE=cross)
    sp.run(['make','-s','-C',src,'O='+str(obj),'-j2','zImage'], check=True)
    require(digest(obj/'.config')==digest(orig/'kernel/obj/.config'), 'config unchanged')
    shutil.copyfile(obj/z, dest/'native')
    pins = {f.name:digest(f) for f in (dest/'native',obj/'.config',src/'mm/filemap.c',
            src/'mm/readahead.c',src/'fs/splice.c',src/'fs/ext4/readpage.c')}
    (dest/'build.json').write_text(json.dumps(pins,indent=2,sort_keys=True)+'\n')


if __name__ == '__main__':
    build(*(Path(p).resolve() for p in sys.argv[1:3]),*sys.argv[3:])
