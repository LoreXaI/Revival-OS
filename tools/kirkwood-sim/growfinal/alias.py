# SPDX-License-Identifier: GPL-3.0-or-later
"""Scalar replay of sync -> expected marker, with no folio allocation or I/O."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from .boundaries import PRE
from .native import MODES, require, sub
from read04.object_arm import digest

# Reuse the scalar gate fixture. Match the G512 field offsets so that the
# source static_assert stays in place. The shim is not a kernel ABI test.
SHIM = sub(PRE, 'grow_pages,size,ra_pages,start,async_size',
           'start,size,async_size,ra_pages,mmap_miss,grow_pages')
SHIM = sub(SHIM, '4224u', '((r)->_index)')
SHIM = sub(SHIM, 'struct file *file;};', 'struct file *file; unsigned _index;};')
SHIM = sub(SHIM, 'struct file_ra_state bdi=', 'struct backing_dev_info {unsigned ra_pages,io_pages;} backing=')
SHIM = sub(SHIM, '(&bdi)', '(&backing)') + r'''
#include <stddef.h>
#include <limits.h>
#define EXPORT_SYMBOL_GPL(x)
#define PAGE_SIZE 4096
#define min(x,y) ((x)<(y)?(x):(y))
#define max(x,y) ((x)>(y)?(x):(y))
#define roundup_pow_of_two(x) (1ul<<(8*sizeof(long)-__builtin_clzl((x)-1)))
#define round_down(x,y) ((x)&~((y)-1))
static unsigned issued, congested, writeback;
#define blk_cgroup_congested() congested
#define force_page_cache_ra(...) assert(0)
#define page_cache_ra_order(ctl,state,ord) do { \
    assert((ctl)->_index==(state)->start); issued++; \
} while(0)
#define do_page_cache_ra(...) assert(0)
#define rcu_read_lock()
#define rcu_read_unlock()
#define page_cache_prev_miss(...) 0
#define page_cache_next_miss(...) 0
#define folio_order(x) 0
#define folio_test_writeback(x) writeback
#define folio_clear_readahead(x)
struct folio { int unused; };
#define RA file.f_ra
'''

TESTS = r'''
static void setup(unsigned io) {
    r._index=0; issued=congested=writeback=0;
    RA=(struct file_ra_state){.ra_pages=32,.prev_pos=-1};
    backing=(struct backing_dev_info){32,io};
    md=(struct mddev){&disk,1,2,0,0};
    sb.s_dev=9; sb.s_magic=53;
    free_pages=756; NR_INACTIVE_FILE=0;
    writers=writable=order=file.f_mode=0;
    length=64<<20;
}

static void buffered(unsigned req,unsigned io,unsigned target) {
    setup(io);
    if(target==1) sb.s_dev=8;
    if(target==2) sb.s_magic=54;
    page_cache_sync_ra(&r,req);
    unsigned size=RA.size, tail=RA.async_size;
    assert(issued==1 && !RA.start && size==min(io,req) && tail==size/2);
    r._index=size-tail;
    unsigned left=req-r._index;
    page_cache_async_ra(&r,NULL,left);
    unsigned next=(TAIL==64 && size==128 && !target)?32:size;
    assert(issued==2 && RA.start==size && RA.size==next && RA.async_size==next);
    printf("buffered %u %u %u %u %u %u %u %u %u\n",
           req,io,target,size,tail,left,RA.start,RA.size,RA.async_size);
}

#if TAIL
static void wide(void) {
    setup(128);
    RA.start=r._index=8192;
    RA.size=RA.async_size=32;
    RA.prev_pos=(8192LL-32)<<12;
    page_cache_async_ra(&r,NULL,16);
    assert(issued==1 && RA.start==8224 && RA.size==128 && RA.async_size==TAIL);
    r._index=RA.start+128-TAIL;
    RA.prev_pos=(loff_t)r._index<<12;
}
#define CHECK(label,change,req,count,width,tail) do { \
    wide(); change; page_cache_async_ra(&r,NULL,req); \
    assert(issued==1+count && RA.start==(count?8352:8224)); \
    assert(RA.size==width && RA.async_size==tail); \
    printf(#label " %u %u %u %u\n",issued-1,RA.start,RA.size,RA.async_size); \
} while(0)
static void guards(void) {
    CHECK(renew, (void)0,32,1,128,TAIL);
    CHECK(eof_exact, length=(8352LL+128)<<12,16,1,128,TAIL);
    CHECK(eof_short, length=((8352LL+128)<<12)-1,16,1,32,32);
    CHECK(prev_lag, RA.prev_pos-=33LL<<12,16,1,32,32);
    CHECK(prev_ahead, RA.prev_pos+=1LL<<12,16,1,32,32);
    CHECK(small, length=SZ_32M-1,16,1,32,32);
    CHECK(oversize, (void)0,33,1,32,32);
    CHECK(bdi_change, backing.ra_pages=64,16,1,32,32);
    CHECK(after_eio, RA.ra_pages/=4,16,1,8,8);
    CHECK(disabled, RA.ra_pages=0,16,0,128,TAIL);
    CHECK(congested, congested=1,16,0,128,TAIL);
    CHECK(writeback, writeback=1,16,0,128,TAIL);
    CHECK(random, file.f_mode=FMODE_RANDOM,16,1,32,32);
    CHECK(noreuse, file.f_mode=FMODE_NOREUSE,16,1,32,32);
    CHECK(write, file.f_mode=FMODE_WRITE,16,1,32,32);
    CHECK(other_writer, writers=1,16,1,32,32);
    CHECK(writable_mapping, writable=1,16,1,32,32);
    CHECK(degraded, md.degraded=1,16,1,32,32);
    CHECK(recovery, md.recovery=1,16,1,32,32);
    CHECK(other_level, md.level=10,16,1,32,32);
    CHECK(other_members, md.raid_disks=3,16,1,32,32);
    CHECK(missing_disk, md.gendisk=NULL,16,1,32,32);
    CHECK(pressure, free_pages=755,16,1,32,32);
    CHECK(clean_cache, free_pages=755; NR_INACTIVE_FILE=2048,16,1,128,TAIL);
}
#endif
int main(void) {
    unsigned req[]={64,128,256}, io[]={32,64,127,128,256};
    for(unsigned i=0;i<3;i++)
        for(unsigned j=0;j<5;j++) buffered(req[i],io[j],0);
    buffered(128,128,1);
    buffered(128,128,2);
#if TAIL
    guards();
#endif
}
'''


def audit(directory, costs):
    cases = {}
    for mode in ('Linux', *MODES):
        src = directory/mode/'mm/readahead.c'
        pin = costs['objects'][mode]['readahead']['source']
        require(digest(src) == pin, 'source mismatch')
        text = src.read_text()
        body = text[text.index('static unsigned long get_init_ra_size'):text.index('/*\n * On-demand readahead')]
        body += text[text.index('static unsigned long ractl_max_pages'):text.index('EXPORT_SYMBOL_GPL(page_cache_async_ra)')]
        tail = {'NG':32, 'NE':64}.get(mode, 0)
        with tempfile.TemporaryDirectory() as tmp:
            check = Path(tmp)/'alias'
            sp.run(['cc','-xc','-std=c11','-O2','-Werror',f'-DTAIL={tail}','-o',check,'-'],
                   text=True, input=SHIM+body+TESTS, check=True)
            out = sp.check_output([check], text=True)
        probes, guards = [], {}
        for line in out.splitlines():
            name, *values = line.split()
            nums = list(map(int,values))
            if name == 'buffered':
                probes.append(nums)
            else:
                guards[name] = nums
        require(len(probes)==17 and len(guards)==(24 if tail else 0), mode)
        cases[mode] = dict(source=pin, probes=probes, guards=guards)
    return dict(scope='host scalar decision only, assumed cold marker, 4 KiB pages',
                targets=['md0 ext4','other device','other filesystem'],
                probes=['req','io_pages','target','sync_size','sync_async','remaining',
                        'next_start','next_size','next_async'],
                guards=['issues_after_grant','start','size','async_size'], cases=cases)


if __name__ == '__main__':
    directory, costs = map(Path, sys.argv[1:])
    print(json.dumps(audit(directory, json.loads(costs.read_bytes())), sort_keys=True, separators=(",",":")))
