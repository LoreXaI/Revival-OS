"""Cross-check extracted ARM32 MD helpers against Linux 6.18.68 with mocked counters."""
from pathlib import Path
import os
import subprocess
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("original", type=Path, help="upstream Linux 6.12.119")
parser.add_argument("candidate", type=Path, help="Linux 6.12.119 with 0008 and 0009 applied")
parser.add_argument("reference", type=Path, help="upstream Linux 6.18.68")
parser.add_argument("output", type=Path, help="fresh private directory")
args = parser.parse_args()
src, fixed, new, d = args.original, args.candidate, args.reference, args.output
d.mkdir()


def extract(path, start, stop='\n}'):
    text = path.read_text()
    i = text.index(start)
    return text[i:text.index(stop, i) + len(stop)] + '\n'


assert extract(src/'drivers/md/md.c','static int is_mddev_idle(')==extract(fixed/'drivers/md/md.c','static int is_mddev_idle(')
code=r'''
#include <stdio.h>
#include <stdbool.h>
#include <stdlib.h>
#include <assert.h>
#include <limits.h>
_Static_assert(sizeof(int) == 4 && sizeof(unsigned long) == 4, "Requires ARM32");
enum { READ, WRITE, DISCARD, ID_RAID4=4, ID_RAID5=5, ID_RAID6=6 };
#define IS_ENABLED(config) simulated_arm
static int simulated_arm=1;
struct block_device {
    unsigned long sectors[3];
    struct { int in_flight[2]; } flight[4];
    bool partition;
    struct gendisk *bd_disk;
};
struct gendisk { struct block_device *part0; };
struct md_rdev { struct block_device *bdev; int last_events; };
struct upstream_rdev { struct block_device *bdev; unsigned long last_events; };
struct mddev {
    struct gendisk *gendisk, *dm_gendisk;
    struct md_rdev parts[4];
    int level, recovery_active;
};
struct upstream_mddev {
    struct gendisk *gendisk, *dm_gendisk;
    struct upstream_rdev parts[4];
    int level, recovery_active;
    unsigned long normal_io_events;
};
#define for_each_possible_cpu(cpu) for ((cpu)=0;(cpu)<4;(cpu)++)
#define part_stat_local_read_cpu(dev, field, cpu) ((dev)->flight[cpu].field)
#define part_stat_read_accum(dev, field) ((dev)->field[READ]+(dev)->field[WRITE]+(dev)->field[DISCARD])
#define bdev_is_partition(dev) ((dev)->partition)
#define blk_mq_in_driver_rw(dev, io) abort()
#define mddev_is_dm(md) (!(md)->gendisk)
#define atomic_read(v) (*(v))
#define rcu_read_lock()
#define rcu_read_unlock()
#define rdev_for_each_rcu(p,m) for((p)=(m)->parts; (p)<(m)->parts+4; (p)++)
#define sync_io_depth(md) 4
'''
code+=extract(src/'drivers/md/md.h','enum sync_action {','\n};')
code+=extract(new/'block/genhd.c','static void bdev_count_inflight_rw(')
code+=extract(new/'block/genhd.c','unsigned int bdev_count_inflight(')
up=extract(new/'drivers/md/md.h','static inline bool raid_is_456(')
up+=extract(new/'drivers/md/md.c','static bool sync_io_within_limit(')
up+=extract(new/'drivers/md/md.c','static bool is_rdev_holder_idle(')
up+=extract(new/'drivers/md/md.c','static bool is_mddev_idle(')
code+=up.replace('struct mddev','struct upstream_mddev').replace('struct md_rdev','struct upstream_rdev').replace('is_mddev_idle','upstream_idle')
code+='''
static int n_legacy = 0;
static int is_mddev_idle(struct mddev *mddev, int init) {
    ++n_legacy;
    return !init;
}
'''
code+=extract(fixed/'drivers/md/md.c','static bool md_normal_io_inflight(')
code+=extract(fixed/'drivers/md/md.c','#define MD_SYNC_IO_DEPTH ')
code+=r'''
static unsigned int seed=191;
static unsigned int next(void) {
    seed=1664525u*seed+1013904223u;
    return seed;
}
int main(void) {
    struct block_device a={0}, part[4]={0}, whole[4]={0};
    struct gendisk disk={&a}, drives[4];
    struct mddev m={.gendisk=&disk};
    struct upstream_mddev u={.gendisk=&disk};
    unsigned long events=0;
    int decisions=0, busy=0, cutoff=0;
    int levels[]={1,10,4,5,6};
    for (int i=0;i<4;i++) {
        m.parts[i].bdev=u.parts[i].bdev=&part[i];
        drives[i].part0=&whole[i];
        part[i].bd_disk=&drives[i];
        part[i].partition=(i!=3);
    }
    for (int k=0;k<5;k++) {
        int threshold=k<2?512:32;
        m.level=u.level=levels[k];
        a.sectors[READ]=ULONG_MAX-12;
        whole[1].sectors[WRITE]=INT_MAX-12;
        for (int i=0;i<100000;i++) {
            bool init=(i%997==0);
            m.recovery_active=u.recovery_active=threshold+(int)(next()%3)-1;
            for(int cpu=0;cpu<4;cpu++)
                for(int dir=0;dir<2;dir++)
                    a.flight[cpu].in_flight[dir]=(int)(next()%5)-2;
            if (next()%7==0) a.sectors[next()%3]+=next()%65;
            for(int j=0;j<4;j++) {
                int dir=next()%3, common=next()%1024;
                whole[j].sectors[dir]+=common;
                part[j].sectors[dir]+=common;
                if (next()%17==0) whole[j].sectors[dir]+=next()%64;
            }
            bool limited=!init && sync_io_within_limit(&u);
            bool ref=limited || upstream_idle(&u,init);
            bool actual=md_sync_may_continue(&m,ACTION_CHECK,&events,init);
            assert(ref==actual && events==u.normal_io_events);
            for (int j=0;j<4;j++) assert((unsigned int)m.parts[j].last_events==u.parts[j].last_events);
            decisions++; busy+=!ref; cutoff+=limited;
        }
    }
    assert(n_legacy==0);
    for(int act=0;act<NR_SYNC_ACTIONS;act++) {
        if (act==ACTION_CHECK) continue;
        assert(!md_sync_may_continue(&m,act,&events,true));
        assert(md_sync_may_continue(&m,act,&events,false));
    }
    m.gendisk=NULL;
    assert(md_sync_may_continue(&m,ACTION_CHECK,&events,false));
    m.gendisk=&disk;
    simulated_arm=0;
    assert(md_sync_may_continue(&m,ACTION_CHECK,&events,false));
    assert(n_legacy==14);
    printf("PASS ARM32 extracted Linux 6.18.68 vs 6.12.119 check helpers: %d decisions, %d busy, %d bypasses; %d fallbacks\n",decisions,busy,cutoff,n_legacy);
}
'''
(d/'decisions.c').write_text(code)
subprocess.run([os.environ['CROSS_COMPILE']+'gcc','-O2','-Wall','-Werror','-static','-fwrapv',d/'decisions.c','-o',d/'decisions.arm'],check=True)
subprocess.run([os.environ['QEMU_ARM'],'-cpu','arm926',d/'decisions.arm'],check=True)
