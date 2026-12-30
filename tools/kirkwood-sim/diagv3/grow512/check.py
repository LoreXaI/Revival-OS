"""Compile the actual selector in a sequential harness. No kernel I/O or lock emulation."""
import hashlib
from pathlib import Path
import tempfile
import subprocess as sp
import sys
import json

root = Path(__file__).resolve().parent
head = r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
typedef unsigned int u32, pgoff_t;
typedef long long loff_t;
typedef uint64_t u64;
#define PAGE_SHIFT 12
#define SZ_32M (32u<<20)
#define FMODE_RANDOM 1
#define DEFINE_SPINLOCK(x) int x
#define spin_lock(x) ((void)(x))
#define spin_unlock(x) ((void)(x))
#define READ_ONCE(x) (x)
#define noinline
#define readahead_index(r) ((r)->idx)
#define inode_to_bdi(i) (i)
#define i_size_read(i) ((i)->size)
#define file_inode(f) ((f)->inode)
#define get_file(f) (f)
struct inode { unsigned ra_pages; loff_t size; };
struct file_ra_state { unsigned ra_pages, size, async_size; loff_t prev_pos; };
struct file { struct inode *inode; struct file_ra_state f_ra; unsigned f_mode; };
struct mapping { struct inode *host; };
struct readahead_control {
    struct file *file;
    struct file_ra_state *ra;
    struct mapping *mapping;
    pgoff_t idx;
};
"""
tail = r"""
static struct inode node={32,1LL<<32};
static struct file file={&node,{32,32,32,0},0};
static struct mapping map={&node};
static struct readahead_control r={&file,&file.f_ra,&map,0};
static u32 hit(unsigned i, unsigned req) {
    r.idx=i; r.ra->prev_pos=(loff_t)i<<12;
    return v3_select(&r,true,req);
}
static void reset(unsigned mode) {
    v3_mode=mode; v3_pin=&file; v3_reader=0; v3_grants=v3_conflicts=v3_next=0;
    node.size=1LL<<32;
}
int main(void) {
    for(unsigned mode=1;mode<=3;mode+=2) {
        unsigned step=mode==1?256:128;
        unsigned origin=262144+32; /* offset 1 GiB + 128 KiB */
        unsigned end=origin+4096;
        for(int d=-1;d<=1;d++) {
            reset(mode);
            node.size=((loff_t)end+32+step)*4096+d;
            for(unsigned i=origin;i<end;i+=32) assert(!hit(i,32));
            assert(hit(end,32)==(d<0?0:mode));
        }
        reset(mode);
        for(unsigned i=origin;i<end;i+=32) assert(!hit(i,16));
        assert(!hit(end,33));
        assert(!hit(end+32,32));
        assert(!hit(end+32+4096,32)); /* seek */
        reset(mode);
        for(unsigned i=origin;i<end;i+=32) assert(!hit(i,32));
        assert(hit(end,32)==mode && v3_first==end && v3_next==end+step);
        file.f_ra.ra_pages=8;
        assert(!hit(end+step,32)); /* shrink after EIO */
        file.f_ra.ra_pages=32;
        assert(!hit(end+step+32,32));
        node.ra_pages=128;
        assert(!hit(end+step+64,32) && v3_conflicts);
        node.ra_pages=32;
        assert(!hit(end+step+96,32) && v3_conflicts);
        reset(mode);
        file.f_mode=FMODE_RANDOM;
        for(unsigned i=origin;i<=end;i+=32) assert(!hit(i,32));
        file.f_mode=0;
    }
    return 0;
}
"""

def check(source):
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='3044a62d153066540ec0888c3f0d3ec6de8784b14d81b7b89be14ea4c21dad83':
        raise ValueError('wrong source')
    s=raw.decode()
    code=s[s.index('enum { V3_GROW'):s.index('static int v3_ra_open')]
    code+=s[s.index('static noinline u32 v3_select'):s.index('static unsigned long ractl_max_pages')]
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'select'
        sp.run(['cc','-std=c11','-Wall','-Werror','-O2','-x','c','-','-o',exe],
               input=(head+code+tail).encode(),check=True)
        sp.run([exe],check=True)
    print('PASS selector 1/3, EOF -1/0/+1 B, jump, EIO state, BDI, RANDOM, req 32/33')

if __name__=='__main__':
    check(Path(sys.argv[1]))
