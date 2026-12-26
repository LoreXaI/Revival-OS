/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Pure userspace ARM926. Keep the existing capture logic and its fixtures. */
#define main original_main
#include "test.c"
#undef main
#define SIZES "0,0,262144,0,0"
#define FILTER "2,2,1,2,1445,10000"
static void save(const char *file, const char *s, int n) {
    assert(n>0 && n<PAGE_SIZE);
    FILE *p=fopen(file,"wb"); assert(p);
    assert(fwrite(s,1,n,p)==(size_t)n && !fclose(p));
}
static void phase(unsigned n, int enabled, int mixed, int loss) {
    char text[PAGE_SIZE];
    static struct inode ino={.data=0};
    struct file f;
    assert(!live && !mv_f25_active && !t0_stride);
    assert(!f25_sizes_set(SIZES,NULL));
    assert(f25_sizes_get(text,NULL)>0 && !strcmp(text,"0 0 262144 0 0\n"));
    assert(live == 8388608 && !t0_banks[0].large);
    assert(t0_get(text,NULL)==-EBUSY && f25_get(text,NULL)==-EBUSY);
    if(enabled) {
        assert(!t0_set("97",NULL));
        if(mixed) assert(!f25_set(FILTER,NULL));
        assert(t0_stride==97 && f25_open(&ino,&f)==-EBUSY);
        assert(f25_sizes_set("0",NULL)==-EBUSY);
    }
    for(unsigned i=0;i<n;++i) poll_event(0,i);
    assert(!f25_set("0",NULL) && !t0_set("0",NULL));
    assert(!mv_f25_active && !t0_stride);
    struct t0_bank *b=&t0_banks[0];
    assert(b->seen==(enabled?n:0) && !t0_banks[1].seen);
    if(enabled) {
        assert(b->lost==(unsigned)loss && b->used+b->lost==(n+96)/97);
        for(unsigned j=0;j<b->used;j++) assert(b->slots[j].id==1+97*j);
        assert(t0_set("97",NULL)==-EBUSY);
        if(mixed) {
            assert(f25_b[0].seen==5*n && !f25_b[1].seen);
            save("t0.txt",text,t0_get(text,NULL));
            save("events.txt",text,f25_get(text,NULL));
            dump(2,n*5,false);
            FILE *p=fopen("poll.bin","wb"); assert(p);
            assert(!f25_open(&ino,&f) && f25_sizes_set("0",NULL)==-EBUSY);
            loff_t off=0;
            for(;;) {
                ssize_t k=f25_read(&f,text,sizeof(text),&off);assert(k>=0);
                if(!k) break;
                assert(fwrite(text,1,k,p)==(size_t)k);
            }
            assert(off==184*b->used && !fclose(p) && !f25_release(&ino,&f));
        }
    }
    printf("active=%d f25=%d seen=%llu saved=%u lost=%llu events=%u alloc=%d\n",
         enabled,mixed,b->seen,b->used,b->lost,f25_b[0].seen,live);
    assert(!f25_sizes_set("0",NULL) && !live && !f25_readers);
}
int main(void) {
    t0_ifindex=2; t0_peer=0;
    phase(8192,0,0,0);
    phase(8192,1,0,0);
    phase(8192,1,1,0);
    phase(8192,0,0,0);
    assert(!t0_stride && !mv_f25_active && !live);
    phase(24832,1,0,0);
    phase(24833,1,0,1);
    return 0;
}
