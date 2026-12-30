/* Host-only fixture. "decision.h" comes from the pinned 6.12.119 RR-LBA tree. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1UL << (n))
#define MaxSector UINT64_MAX
#define module_param(...)
#define MODULE_PARM_DESC(...)
#define READ_ONCE(v) (v)
#define unlikely(v) (v)
#define MKDEV(a,b) (((a)<<20)|(b))
#define MD_MAJOR 9
#define mddev_is_clustered(d) ((d)->cluster)
#define rdev_for_each_rcu(p,d) for (p=(d)->members; p<(d)->members+(d)->count; p++)
#define bdev_nonrot(b) (b)
#define rdev_has_badblock(r,s,l) ((r)->overlap)
#define test_bit(bit,p) (*(p) & BIT(bit))
#define clear_bit(bit,p) (*(p) &= ~BIT(bit))
#define is_power_of_2(n) ((n) && !((n) & ((n)-1)))
#define IO_BLOCKED 1
typedef uint64_t sector_t;
struct md_rdev {
    struct { int count; } badblocks;
    int raid_disk, bdev, overlap;
    unsigned long flags;
    sector_t recovery_offset;
};
struct mddev {
    struct md_rdev members[5];
    int count, gendisk, unit, external, cluster, raid_disks, degraded, first;
    unsigned long recovery;
    sector_t resync_offset, reshape_position;
};
struct r1conf {
    struct mddev *mddev;
    int raid_disks, nonrot_disks;
    struct {struct md_rdev *rdev;} mirrors[4];
};
struct r1bio {int bios[4], sectors; sector_t sector; unsigned long state;};
enum { R1BIO_FailFast };
static int rcu, normal, updates, fallback, chosen;
#define rcu_read_lock() (rcu++)
#define rcu_read_unlock() (rcu--)
#define raid1_should_read_first(d,s,n) ((d)->first)
#define choose_first_rdev(c,b,n) (fallback=1,-2)
#define choose_best_rdev(c,b) (normal++,chosen)
#define choose_bb_rdev(c,b,n) (fallback=2,-1)
#define choose_slow_rdev(c,b,n) (fallback=3,-1)
#define update_read_sectors(c,d,s,n) (updates++)
#include "decision.h"

static unsigned int cases;
static struct mddev md, orig;
static struct r1conf conf, standard;
static struct r1bio bio;
static void check(bool retry, bool native)
{
    int len = -1;
    normal = updates = fallback = 0;
    bio.state = BIT(R1BIO_FailFast);
    int got = read_balance(&conf, &bio, &len, retry);
    assert(rcu == 0 && !bio.state);
    if (md.first) {
        assert(fallback == 1 && got == -2 && !normal && !updates);
    } else if (native && chosen < 0) {
        assert(fallback == 3 && got == -1 && normal == 1 && !updates);
    } else {
        assert(!fallback && normal == native && len == bio.sectors && updates == 1);
        assert(got == (native ? chosen : (int)(bio.sector / (2 * read_region_kb) % 2)));
    }
    cases++;
}
#define VETO(v, x) do { (v) = (x); check(false,true); md=orig; conf=standard; } while(0)
int main(void)
{
    md=(struct mddev){.gendisk=1,.unit=MKDEV(9,0),.count=2,.raid_disks=2,
                      .resync_offset=MaxSector,.reshape_position=MaxSector};
    conf=(struct r1conf){.mddev=&md,.raid_disks=2};
    for(int d=0; d<2; ++d){
        md.members[d]=(struct md_rdev){.flags=BIT(In_sync),.raid_disk=d};
        conf.mirrors[d].rdev=&md.members[d];
    }
    orig=md; standard=conf;
    bio.sectors=256;
    int flags[]={Faulty,WriteMostly,Nonrot,FailFast,Replacement,WantReplacement,
                 Blocked,BlockedBadBlocks,WriteErrorSeen,Bitmap_sync};
    for(chosen=-1; chosen<=1; ++chosen) {
        for(int bit=7; bit<=15; ++bit) {
            read_region_kb=1U<<bit;
            for(int j=0; j<2; ++j) {
                bio.sector=(UINT64_C(1)<<32)+j*2*read_region_kb;
                check(false,false);
                check(true,true);
                VETO(md.first,1); VETO(md.count,1); VETO(md.count,3);
                VETO(md.cluster,1); VETO(md.external,1); VETO(md.degraded,1);
                VETO(md.unit,MKDEV(9,1)); VETO(md.unit,MKDEV(10,0));
                VETO(md.gendisk,0); VETO(md.raid_disks,3); VETO(conf.raid_disks,1);
                VETO(conf.nonrot_disks,1); VETO(md.reshape_position,0);
                VETO(md.resync_offset,bio.sector+bio.sectors);
                for(int k=0;k<32;k++) VETO(md.recovery,BIT(k));
                for(int d=0;d<2;d++){
                    struct md_rdev *p=&md.members[d];
                    VETO(conf.mirrors[d].rdev,NULL);
                    VETO(conf.mirrors[2+d].rdev,&md.members[2+d]);
                    VETO(p->raid_disk,1-d); VETO(p->bdev,1);
                    VETO(p->flags,0); VETO(p->badblocks.count,1);
                    VETO(p->overlap,1);
                    for(unsigned k=0;k<sizeof(flags)/sizeof(*flags);k++)
                        VETO(p->flags,BIT(In_sync)|BIT(flags[k]));
                    bio.bios[d]=IO_BLOCKED; check(false,true); bio.bios[d]=0;
                }
            }
        }
        unsigned bad[]={0,1,64,127,129,192,32769,65536,UINT32_MAX};
        for(unsigned j=0;j<sizeof(bad)/sizeof(*bad);j++){
            read_region_kb=bad[j]; check(false,true);
        }
    }
    printf("PASS %u host decisions, native callees stubbed\n",cases);
}
