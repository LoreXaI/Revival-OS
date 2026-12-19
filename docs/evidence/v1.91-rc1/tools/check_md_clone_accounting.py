"""Run the Linux MD accounting fixture on extracted source under ARM926."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--arch", choices=("arm926", "x86_64"), default="arm926")
parser.add_argument("source", type=Path, help="Linux source tree")
parser.add_argument("output", type=Path, help="new directory for generated files")
parser.add_argument("--patch", type=Path, help="apply the tested MD diff to a temporary copy")
parser.add_argument("--expect-leaks", type=int, choices=(0, 16), help="override the expected case count")
args = parser.parse_args()
source = args.source.resolve()
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)

md_paths = ("drivers/md/md.c", "drivers/md/md.h")
with tempfile.TemporaryDirectory() as temporary:
    md_content = {}
    if args.patch:
        patch_root = Path(temporary)
        for name in md_paths:
            target = patch_root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, target)
        subprocess.run(
            ["patch", "--batch", "--forward", "--fuzz=0", "-p1",
             "-i", str(args.patch.resolve())],
            cwd=patch_root, check=True,
        )
        md_content = {name: (patch_root / name).read_text() for name in md_paths}

modern = "void md_free_cloned_bio(" not in (source / md_paths[0]).read_text()


def extract(path, start, stop="\n}"):
    text = md_content[path] if path in md_content else (source / path).read_text()
    offset = text.index(start)
    return text[offset:text.index(stop, offset) + len(stop)] + "\n"


code=r"""
#include <stdio.h>
#include <stdbool.h>
#include <stdlib.h>
#include <assert.h>
#include <limits.h>
#include <stddef.h>
#ifdef SIMULATE_WIDE_JIFFIES
_Static_assert(sizeof(unsigned long) == 8, "LP64");
#else
_Static_assert(sizeof(unsigned long) == 4, "ARM32");
#endif
enum req_op { READ, WRITE };
unsigned long jiffies;
typedef unsigned long long sector_t;
struct gendisk { bool queue; };
struct block_device { struct gendisk *bd_disk; int in_flight[2], ios[2], sectors[2], nsecs[2]; };
struct bio { struct block_device *bi_bdev; void *bi_private; void (*bi_end_io)(struct bio *);
             int bi_status; enum req_op op; struct { sector_t bi_sector; } bi_iter; };
struct mddev { bool bitmap; int active_io; };
#define op_is_write(op) ((op)==WRITE)
#define op_stat_group(op) (op)
#define part_stat_lock()
#define part_stat_unlock()
#define part_stat_local_inc(bdev,field) ((bdev)->field++)
#define part_stat_local_dec(bdev,field) ((bdev)->field--)
#define part_stat_inc(bdev,field) ((bdev)->field++)
#define part_stat_add(bdev,field,x) ((bdev)->field+=(x))
#define jiffies_to_nsecs(t) (t)
#define update_io_ticks(b,t,c)
#define READ_ONCE(t) (t)
#define bio_op(b) ((b)->op)
#define bio_data_dir(b) bio_op(b)
#define bio_sectors(b) 8
#define blk_queue_io_stat(q) (q)
#define container_of(ptr,type,field) ((type*)((char*)(ptr)-offsetof(type,field)))
#define md_bitmap_start(m,c) abort()
#define md_bitmap_end(m,c) abort()
#define bio_put(b) (++puts_count)
#define bio_endio(b) (++endio_count)
#define percpu_ref_get(p) ((*(p))++)
#define percpu_ref_put(p) ((*(p))--)
#define bio_alloc_clone(bdev,bio,gfp,bset) (&storage.bio_clone)
"""
code+="""
#include <string.h>
enum stat_group {STAT_READ,STAT_WRITE,STAT_DISCARD};
#define md_bitmap_enabled(m,x) ((m)->bitmap)
#define HZ 100
#define for_each_possible_cpu(cpu) for ((cpu)=0; (cpu)<1; (cpu)++)
#define part_stat_local_read_cpu(dev, field, cpu) ((dev)->field)
#define blk_mq_in_driver_rw(dev, io) abort()
static int puts_count, endio_count;
struct completion {int done;};
#define complete(p) ((p)->done++)
#define unlikely(x) (x)
"""
code+=extract('include/linux/jiffies.h','#define INITIAL_JIFFIES','\n')
code+=extract('drivers/md/md.h','struct md_io_clone {','\n};')
code+='static struct md_io_clone storage;\n'
if modern:
    code+='#define bdev_is_partition(bdev) false\n#define bdev_whole(bdev) (bdev)\n'
    for fn in ['static inline void bdev_inc_in_flight(', 'static inline void bdev_dec_in_flight(']:
        code+=extract('block/blk.h',fn)
for fn in ['unsigned long bdev_start_io_acct(', 'unsigned long bio_start_io_acct(', 'void bdev_end_io_acct(', 'void bio_end_io_acct_remapped(']:
    code+=extract('block/blk-core.c',fn)
code+=extract('include/linux/blkdev.h','static inline void bio_end_io_acct(')
if 'unsigned int bdev_count_inflight(' in (source / 'block/genhd.c').read_text():
    code+=extract('block/genhd.c','static void bdev_count_inflight_rw(')
    code+=extract('block/genhd.c','unsigned int bdev_count_inflight(')
else:
    code+=extract('block/genhd.c','unsigned int part_in_flight(')
    code+='#define bdev_count_inflight(p) part_in_flight(p)\n'
for fn in ['static void md_end_clone_io(', 'static void md_clone_bio(', 'void md_account_bio(', 'void md_free_cloned_bio(']:
    if not (modern and fn.startswith('void md_free_cloned_bio(')):
        code+=extract('drivers/md/md.c',fn)
code+=r"""
int main(void) {
#ifdef SIMULATE_WIDE_JIFFIES
    assert(INITIAL_JIFFIES + 300UL*HZ == (1UL << 32));
    unsigned long ts[] = {ULONG_MAX, 0, 1};
#else
    unsigned long ts[] = {INITIAL_JIFFIES + 300UL*HZ - 1, INITIAL_JIFFIES + 300UL*HZ,
                          INITIAL_JIFFIES + 300UL*HZ + 1};
#endif
    assert(ts[0]==ULONG_MAX && !ts[1] && ts[2]==1);
    int tests=0, leaks=0, count[2][3]={0}, sticky=0;
    puts("path,op,start,finish,start_enabled,end_enabled,error,inflight,ios,sectors,ticks");
    for(int path=0;path<2;path++) for(int op=0;op<2;op++) for(int i=0;i<3;i++)
    for(int enabled=0;enabled<2;enabled++) for(int change=0;change<2;change++) for(int error=0;error<2;error++) {
        struct gendisk disk={enabled};
        struct block_device bdev={.bd_disk=&disk};
        struct bio orig={.bi_bdev=&bdev,.op=op}, *b=&orig;
        struct mddev m={0};
        puts_count=endio_count=0;
        memset(&storage,0,sizeof(storage));
        jiffies=ts[i];
        md_account_bio(&m,&b);
        assert(b!=&orig && bdev.in_flight[op]==enabled && m.active_io==1);
        disk.queue=enabled^change;
        b->bi_status=error;
        jiffies+=2;
        if(path) md_free_cloned_bio(b); else b->bi_end_io(b);
        assert(!m.active_io && orig.bi_status==error && puts_count==1 && endio_count==!path);
        unsigned pending=bdev_count_inflight(&bdev);
        assert(pending==bdev.in_flight[op] && !bdev.in_flight[op^1]);
        assert(!pending || (pending==1 && !ts[i] && enabled));
        int recorded=enabled-pending;
        assert(bdev.ios[op]==recorded && bdev.sectors[op]==8*recorded && bdev.nsecs[op]==2*recorded);
        printf("%s,%s,%lu,%lu,%d,%d,%d,%u,%d,%d,%d\n",path?"free":"endio",op?"write":"read",ts[i],jiffies,enabled,disk.queue,error,pending,bdev.ios[op],bdev.sectors[op],bdev.nsecs[op]);
        if(pending) {
            leaks++; count[path][i]++;
            disk.queue=true;
            b=&orig;
            memset(&storage,0,sizeof(storage));
            orig.bi_status=0;
            md_account_bio(&m,&b);
            assert(bdev_count_inflight(&bdev)==2);
            jiffies+=3;
            b->bi_end_io(b);
            assert(!m.active_io && bdev_count_inflight(&bdev)==1 && bdev.ios[op]==1 && bdev.sectors[op]==8 && bdev.nsecs[op]==3);
            sticky++;
        }
        tests++;
    }
    fprintf(stderr,"tested=%d leaks=%d sticky_after_another_bio=%d endio[max,zero,one]=[%d,%d,%d] free[max,zero,one]=[%d,%d,%d]\n",tests,leaks,sticky,count[0][0],count[0][1],count[0][2],count[1][0],count[1][1],count[1][2]);
    assert(tests==96 && (leaks==0 || leaks==16));
}
"""
if modern:
    code=code.replace('if(path) md_free_cloned_bio(b); else b->bi_end_io(b);', """struct completion reshape={0};
        assert(!b->bi_private);
        if(path) b->bi_private=&reshape;
        b->bi_end_io(b);
        assert(reshape.done==path);""").replace('path?"free"', 'path?"reshape"').replace(' free[max,zero,one]',' reshape[max,zero,one]')
cfile = output / "fixture.c"
executable = output / "fixture"
cfile.write_text(code)
options = ["-O2", "-Wall", "-Werror", "-fwrapv"]
if args.arch == "arm926":
    compiler = os.getenv("CROSS_COMPILE", "arm-linux-gnueabi-") + "gcc"
    options.extend(["-static", "-march=armv5te", "-marm"])
    runner = [os.getenv("QEMU_ARM", "qemu-arm"), "-cpu", "arm926", executable]
else:
    compiler = os.getenv("REVIVAL_HOST_CC", "gcc")
    options.extend(["-m64", "-DSIMULATE_WIDE_JIFFIES"])
    runner = [executable]
subprocess.run([compiler, *options, cfile, "-o", executable], check=True)
with (output / "cases.csv").open("w") as stream:
    run = subprocess.run(
        runner, stdout=stream, stderr=subprocess.PIPE, text=True, check=True,
    )
(output / "summary.txt").write_text(run.stderr)
print(run.stderr, end="")
expected_leaks = args.expect_leaks
if expected_leaks is None:
    expected_leaks = 0 if args.patch else 16
if f"leaks={expected_leaks} " not in run.stderr:
    raise SystemExit(f"Unexpected result. Expected {expected_leaks} accounting leaks.")
