/* SPDX-License-Identifier: GPL-2.0-or-later */
static struct r1conf conf;
static struct mddev md;
static struct md_rdev r[2];
void reset(int kib,int nonrot, int opt_kib, int degraded) {
    memset(&conf,0,sizeof(conf));
    memset(r,0,sizeof(r));
    conf.raid_disks=2;
    conf.nonrot_disks=nonrot*2;
    conf.mddev=&md;
    md.degraded=degraded;
    hdd_next_kib=kib;
    for(int i=0;i<2;++i){
        conf.mirrors[i].seq_start=MaxSector;
        conf.mirrors[i].rdev=&r[i];
        r[i].flags=nonrot;
        r[i].bdev=opt_kib*1024;
    }
}
int issue(unsigned pos, int len, int rr, int skip) {
    struct r1bio bio={.sector=pos};
    if(skip>=0)bio.bios[skip]=IO_BLOCKED;
    int d=rr ? !!(pos & (rr<<1)) : choose_best_rdev(&conf,&bio);
    if(d>=0)update_read_sectors(&conf,d,pos,len);
    return d;
}
int done(int d,unsigned end) {
    conf.mirrors[d].head_position=end;
    return --r[d].nr_pending;
}
/* Only for frozen Linux decisions. Keep seq_start up to first divergence. */
void snapshot(unsigned a,unsigned b,unsigned c,unsigned d,unsigned p,unsigned q) {
    conf.mirrors[0].next_seq_sect=a;
    conf.mirrors[1].next_seq_sect=b;
    conf.mirrors[0].head_position=c;
    conf.mirrors[1].head_position=d;
    r[0].nr_pending=p;
    r[1].nr_pending=q;
}
