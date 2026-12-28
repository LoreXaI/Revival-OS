// SPDX-License-Identifier: GPL-2.0-only
/* Exercise process_checks from the pinned tree. BIOs have no backing device. */
#define PAGE_SIZE P
#define PAGE_SHIFT 12
#define RESYNC_PAGES MAXP
#define MD_RECOVERY_CHECK 0
#define REQ_OP_READ 0
#define end_sync_read ((void*)1)
typedef int blk_status_t;
struct page {unsigned char data[P];};
struct resync_pages { void *raid_bio; struct page *pages[MAXP]; };
struct bio_vec {int bv_len;};
struct bvec_iter_all {int i;};
struct bio {
    void *bi_end_io;
    int bi_status;
    struct resync_pages *bi_private;
    struct {int bi_sector;} bi_iter;
    struct bio_vec vec[MAXP];
    int n;
};
struct device {int bdev,data_offset,pending;};
struct r1conf {int raid_disks; struct { struct device *rdev;} mirrors[4];};
struct mddev {struct r1conf *private;int resync_mismatches,recovery;};
struct r1bio {struct mddev *mddev;int sectors,sector,read_disk;struct bio *bios[4];};
static predicate active;
static int copied;
#define get_resync_pages(b) ((b)->bi_private)
#define bio_reset(b,dev,op) ((b)->bi_status=0)
#define rdev_dec_pending(dev,md) (--(dev)->pending)
#define page_address(p) ((void *)(p))
#define test_bit(bit,address) ((*(address)) & (1<<(bit)))
#define atomic64_add(n,address) (*(address)+=(n))
#define bio_copy_data(dest,src) (copied++)
#define bio_for_each_segment_all(v,b,it) for((it).i=0;(it).i<(b)->n && ((v)=&(b)->vec[(it).i]);(it).i++)
static void md_bio_reset_resync_pages(struct bio *b,struct resync_pages *rp,int len)
{
    REQUIRE(rp==b->bi_private);
    b->n=0;
    while(len>0) {
        REQUIRE(b->n<MAXP);
        b->vec[b->n++].bv_len=len>P?P:len;
        len-=P;
    }
}
#define memcmp active
#include "checks.inc"
#undef memcmp

static void decision_test(void)
{
    unsigned total=0;
    memcpy(y,x,sizeof(x));
    const int sizes[]={1,7,8,9,15,16,63,64,127,128};
    for(int s=0;s<10;s++) for(int check=0;check<2;check++)
    for(int mode=0;mode<7;mode++) {
        int n=sizes[s]*512;
        /* Whole failure without a readable primary is excluded by sync_request_write. */
        int pos=mode==1?0:mode==2?n-1:mode==3?n:mode==6?n/2:-1;
        if(pos==(int)sizeof(y))continue;
        if(pos>=0)y[pos]^=0x40;
        if(mode==6)y[n-1]^=0x80;
        for(int k=0;k<COUNT;k++) {
            struct r1conf config={.raid_disks=2};
            struct mddev md={.private=&config,.recovery=check};
            struct r1bio r={.mddev=&md,.sectors=sizes[s]};
            struct device dev[4]={0};
            struct resync_pages pages[4]={0};
            struct bio bios[4]={0};
            for(int i=0;i<4;i++) {
                config.mirrors[i].rdev=&dev[i];
                r.bios[i]=&bios[i];
                bios[i].bi_private=&pages[i];
                if(i<2){
                    bios[i].bi_end_io=end_sync_read;
                    bios[i].bi_status=(mode==4+i);
                    dev[i].pending=1;
                    for(int j=0;j<MAXP;j++)
                        pages[i].pages[j]=(struct page*)((i?y:x)+P*j);
                }
            }
            copied=0;active=methods[k];
            process_checks(&r);
            int primary=mode==4;
            int mismatch=mode!=0 && mode!=3;
            int request_copy=mode==4 || mode==5 || (mismatch && !check);
            REQUIRE(r.read_disk==primary && md.resync_mismatches==mismatch*r.sectors);
            REQUIRE(copied==request_copy && !dev[primary].pending);
            REQUIRE(dev[1-primary].pending==request_copy);
            REQUIRE(!bios[primary].bi_end_io && !!bios[1-primary].bi_end_io==request_copy);
            total++;
        }
        if(pos>=0)y[pos]^=0x40;
        if(mode==6)y[n-1]^=0x80;
    }
    REQUIRE(!memcmp(x,y,sizeof(x)));
    printf("decisions %u\n",total);
}
