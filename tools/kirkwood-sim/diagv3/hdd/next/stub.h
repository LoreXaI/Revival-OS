/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Test only. Two readable members. Choice and sequential state from Linux. */
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
typedef uint64_t sector_t;
#define MaxSector UINT64_MAX
#define module_param(...)
#define MODULE_PARM_DESC(...)
#define atomic_inc(p) (++*(p))
#define atomic_read(p) (*(p))
#define test_bit(bit,p) (*(p))
#define set_bit(bit,p) (*(p)=1)
#define abs(x) ((int64_t)(x) < 0 ? -(x) : (x))
#define READ_ONCE(v) (v)
#define MKDEV(a,b) 0
#define bdev_io_opt(b) (b)
#define IO_BLOCKED (-1)
#define is_power_of_2(n) (!((n)&((n)-1)))
struct md_rdev { int flags, nr_pending, bdev; };
struct raid1_info { sector_t head_position, next_seq_sect, seq_start; struct md_rdev *rdev; };
struct r1bio { sector_t sector; int bios[4], state; };
struct mddev { int unit, degraded, recovery; };
struct r1conf { struct raid1_info mirrors[4]; int raid_disks, nonrot_disks; struct mddev *mddev; };
static bool rdev_readable(struct md_rdev *r, struct r1bio *b){return r!=NULL;}
