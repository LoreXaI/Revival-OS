/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host only. Two slots and two spare slots. Single overlapping BBL interval. */
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef uint64_t sector_t;
#define MaxSector UINT64_MAX
#define module_param(...)
#define MODULE_PARM_DESC(...)
#define atomic_inc(p) (++*(p))
#define atomic_read(p) (*(p))
#define BIT(n) (1u<<(n))
#define test_bit(bit,p) (*(p)&BIT(bit))
#define clear_bit(bit,p) (*(p)&=~BIT(bit))
#define set_bit(bit,p) (*(p)|=BIT(bit))
#define abs(x) ((int64_t)(x) < 0 ? -(x) : (x))
#define READ_ONCE(v) (v)
#define MKDEV(a,b) 0
#define bdev_io_opt(b) ((b)*131072)
#define bdev_nonrot(b) (b)
#define IO_BLOCKED (-1)
#define is_power_of_2(n) (!((n)&((n)-1)))
#define mddev_is_clustered(d) 0
#define READ 0
#define rcu_read_lock()
#define rcu_read_unlock()
#define rdev_for_each_rcu(d,m) for ((d)=r; (d)<r+2; ++(d))
#define unlikely(x) (x)
#define MD_FAILFAST 4
#define R1BIO_FailFast 0
#define R1BIO_Uptodate 1
#define REQ_RAHEAD 1
#define REQ_NOWAIT 2
#define spin_lock_irqsave(p,f) ((f)=0)
#define spin_unlock_irqrestore(p,f) ((void)(f))
enum {
	Nonrot, Faulty, In_sync, WriteMostly, FailFast, Replacement, WantReplacement,
	Blocked, BlockedBadBlocks, WriteErrorSeen, Bitmap_sync
};
struct mddev {
	int unit, degraded, recovery, external, gendisk, raid_disks;
	sector_t resync_offset, reshape_position;
};
struct md_rdev {
	unsigned flags;
	int nr_pending, bdev, raid_disk;
	sector_t recovery_offset;
	struct { int count; sector_t start; int len; } badblocks;
};
struct raid1_info { sector_t head_position, next_seq_sect, seq_start; struct md_rdev *rdev; };
struct r1bio { sector_t sector; int sectors, bios[4], state; struct mddev *mddev; };
struct r1conf { struct raid1_info mirrors[4]; int raid_disks, nonrot_disks; struct mddev *mddev; };
struct bio { int bi_opf; };
static struct md_rdev r[4];
static struct { int (*area_resyncing)(struct mddev *, int, sector_t, sector_t); } *md_cluster_ops;
static int is_badblock(struct md_rdev *d, sector_t pos, int n, sector_t *first, int *len)
{
	*first=d->badblocks.start;
	*len=d->badblocks.len;
	return d->badblocks.count && pos+n>*first && pos<*first+*len;
}
