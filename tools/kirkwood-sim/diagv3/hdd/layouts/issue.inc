/* SPDX-License-Identifier: GPL-2.0-or-later */
static int ff;
int failfast(void) { return ff; }

int issue(unsigned pos, int len, int kind, unsigned mask)
{
    struct r1bio bio={.sector=pos,.sectors=len};
    for (int i=0;i<conf.raid_disks;++i) {
        if (!(mask & (1u<<i))) continue;
        switch (kind) {
        case 0: bio.bios[i]=IO_BLOCKED; break;
        case 1: conf.mirrors[i].rdev=NULL; break;
        case 2: r[i].flags |= Faulty; break;
        case 3: r[i].flags |= WriteMostly; break;
        case 4: r[i].flags &= ~In_sync; break;
        case 5: r[i].bad=1; break;
        }
    }
    int d=choose_best_rdev(&conf,&bio);
    ff=bio.state;
    if (d>=0) update_read_sectors(&conf,d,pos,len);
    return d;
}

/* Only the predicate, before any traversal of replacement candidates. */
int eligible(int slot)
{
    if (slot>=0) conf.mirrors[slot].rdev=&r[0];
    return should_choose_next(&conf,0);
}

void busy_others(void)
{
    for (int i=1;i<conf.raid_disks;i++)
        r[i].nr_pending=1;
}

/* Linux consumer predicate. The value 1 records that the OR was executed. */
#define MD_FAILFAST 1
#define R1BIO_FailFast 1
#define FailFast 16
int consumer(int disk, int member_fast)
{
    struct raid1_info *mirror=&conf.mirrors[disk];
    struct r1bio actual={.state=ff}, *r1_bio=&actual;
    struct { int bi_opf; } read={0}, *read_bio=&read;
    if (member_fast) mirror->rdev->flags |= FailFast;
    /* CONSUMER */
    return read.bi_opf;
}
