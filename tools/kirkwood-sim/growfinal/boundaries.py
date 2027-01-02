# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the actual GROW gate with scalar kernel inputs on the host."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from .variants import MODES, require
from .recover import HELPER
from .md import digest

PRE=r'''
#include <stdint.h>
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#define PAGE_SHIFT 12
#define SZ_32M (32u<<20)
#define noinline
#define unlikely(x) (x)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) (x)=(y)
#define MKDEV(m,n) 9
#define EXT4_SUPER_MAGIC 53
#define S_ISREG(x) ((x)==1)
#define FMODE_RANDOM 1
#define FMODE_NOREUSE 2
#define FMODE_WRITE 4
#define test_bit(bit,v) (*(v))
#define readahead_index(r) 4224u
#define mapping_min_folio_order(m) order
#define inode_to_bdi(i) (&bdi)
#define file_inode(f) (&node)
#define i_size_read(i) length
#define inode_is_open_for_write(i) writers
#define mapping_writably_mapped(m) writable
#define nr_free_pages() free_pages
#define global_node_page_state(v) (v)
#define totalram_pages() ram
typedef unsigned pgoff_t;
typedef uint64_t u64;
typedef int64_t loff_t;
struct file_ra_state {unsigned grow_pages,size,ra_pages,start,async_size; loff_t prev_pos;};
struct gendisk {struct mddev *private_data;};
struct mddev {struct gendisk *gendisk; int level,raid_disks,degraded,recovery;};
struct block {int bd_dev; struct gendisk *bd_disk;};
struct type {const char *name;};
struct super_block {int s_dev,s_magic;struct block *s_bdev;struct type *s_type;};
struct inode {struct super_block *i_sb; int i_mode;};
struct file {struct file_ra_state f_ra;unsigned f_mode;};
struct map {struct inode *host;};
struct readahead_control {struct map *mapping;struct file_ra_state *ra;struct file *file;};
static struct mddev md;
static struct gendisk disk={&md};
static struct block dev={9,&disk};
static struct type type={"ext4"};
static struct super_block sb={9,53,&dev,&type};
static struct inode node={&sb,1};
static struct map map={&node};
static struct file file;
static struct file_ra_state bdi={.ra_pages=32};
static struct readahead_control r={&map,&file.f_ra,&file};
static unsigned writers,writable,order,free_pages,totalreserve_pages=500,
                NR_INACTIVE_FILE,NR_FILE_DIRTY,NR_WRITEBACK,ram=65536;
static loff_t length;
'''
MAIN=r'''
#define RA file.f_ra
#define SETUP(c) do { \
    RA=(struct file_ra_state){c,32,32,4224,32,4224LL<<12}; \
    length=40<<20; md=(struct mddev){&disk,1,2,0,0}; \
    writers=writable=order=file.f_mode=0;free_pages=756;bdi.ra_pages=32; \
} while(0)
#define DENY(stmt) do { SETUP(mature); stmt; assert(!grow512(&r,16) && RA.grow_pages==0); } while(0)
int main(void) {
    unsigned mature=EARLY?4128:4096, count=0;
    SETUP(0);
    for (unsigned j=0;j<128;j++) {
        assert(!grow512(&r,16) && RA.grow_pages==32*(j+1));
    }
    assert(grow512(&r,16)==(EARLY?32:1) && RA.grow_pages==mature);
    assert(grow512(&r,32)==(EARLY?64:1));
    DENY(md.degraded=1); DENY(md.recovery=1); DENY(md.raid_disks=3);
    DENY(md.level=10); DENY(md.gendisk=NULL);
    DENY(writers=1); DENY(writable=1); DENY(order=1);
    DENY(file.f_mode=1); DENY(file.f_mode=2); DENY(file.f_mode=4);
    DENY(RA.prev_pos-=64<<12); DENY(RA.prev_pos+=1<<12);
    DENY(RA.ra_pages=8); DENY(bdi.ra_pages=64); DENY(RA.size=64);
    DENY(RA.async_size=1); DENY(length=SZ_32M-1);
    SETUP(mature); assert(!grow512(&r,0));
    SETUP(mature); assert(!grow512(&r,33));
    for(unsigned d=0;d<=512;d+=512)
    for(unsigned w=0;w<=256;w+=256)
    for(unsigned f=755;f<758;f++)
    for(unsigned i=0;i<3;i++) {
        SETUP(mature);
        NR_FILE_DIRTY=d; NR_WRITEBACK=w; free_pages=f;
        NR_INACTIVE_FILE=2047+i+d+w;
        bool veto=f==755 && i==0;
        assert(!!grow512(&r,16)==!veto);
        if (veto) assert(RA.start+(unsigned)RA.size==4224+(EARLY?64:32));
        count++;
    }
#if RECOVER
    for(unsigned c=32;c<4096;c+=32) {
        SETUP(c);
        unsigned s=grow_pair(&RA,4256,16,c,'S');
        assert(s==c+1);
        assert(!grow_pair(&RA,4256,32,c,'S'));
        assert(!grow_pair(&RA,4288,16,c,'S'));
        assert(!grow_pair(&RA,4256,16,mature,'S'));
        RA.start=4256; RA.async_size=1;
        unsigned x=grow_pair(&RA,4224,16,s,'X');
        assert(x==c+3);
        RA.prev_pos=4272LL<<12;
        assert(grow_pair(&RA,4287,1,x,'A')==c);
        unsigned a=grow_pair(&RA,4287,1,s,'A');
        assert(a==c+2);
        RA.start=4288; RA.async_size=32; RA.prev_pos=4288LL<<12;
        assert(grow_pair(&RA,4224,16,a,'X')==c);
        RA.grow_pages=a; assert(!grow512(&r,16) && !RA.grow_pages);
    }
#endif
    printf("%u\n", count);
}
'''

def audit(src,m):
    s=src.read_text()
    r=m.endswith('-R')
    require((HELPER in s)==r,'helper')
    body=s[s.index('static noinline ',s.index('static_assert(PAGE_SIZE')):s.index('void page_cache_async_ra(')]
    code=PRE+(HELPER if r else '')+body+MAIN
    with tempfile.TemporaryDirectory() as d:
        cc=Path(d)/'check'
        sp.run(['cc','-xc','-std=c11','-O2','-Wall','-Werror','-o',cc,
                '-DEARLY='+str(int(m.startswith('E'))),'-DRECOVER='+str(int(r)),'-'],
               input=code,text=True,check=True)
        return dict(pressure=int(sp.check_output([cc])),pair_levels=127 if r else 0,source=digest(src))

if __name__=='__main__':
    print(json.dumps({m:audit(Path(sys.argv[1])/m/'phase/mm/readahead.c',m) for m in MODES},
                     sort_keys=True, indent=2))
