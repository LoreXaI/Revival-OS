/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
typedef uint64_t sector_t;
#define sector_div(v,n) ({int rem=(v)%(n); (v)/=(n); rem;})
struct geom {
    int raid_disks, far_set_size, near_copies, far_copies, far_offset;
    int chunk_shift, chunk_mask, stride;
};
struct r10bio {
    sector_t sector;
    struct { int devnum; sector_t addr; } devs[2];
};
/* MAP */
int n2(unsigned pos)
{
    struct geom geo={.raid_disks=4,.far_set_size=4,.near_copies=2,.far_copies=1,
                     .chunk_shift=8,.chunk_mask=255};
    struct r10bio bio={.sector=pos};
    __raid10_find_phys(&geo,&bio);
    if (bio.devs[0].addr!=bio.devs[1].addr) return -1;
    return (bio.devs[0].addr<<4) | (bio.devs[1].devnum<<2) | bio.devs[0].devnum;
}
