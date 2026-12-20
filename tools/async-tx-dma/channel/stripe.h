/* SPDX-License-Identifier: GPL-2.0-only */
/* Confine fixture to an individual stripe with no batch, log or concurrent writers. */
enum { R5_Wantcompute, R5_Wantdrain, R5_InJournal, R5_Discard };
enum { reconstruct_state_prexor_drain_run=1 };
struct raid5_percpu { struct page *src[8]; unsigned offsets[8]; addr_conv_t tmp[8]; };
#define to_addr_page(p,i) ((p)->src)
#define to_addr_offs(s,p) ((p)->offsets)
#define to_addr_conv(s,p,i) ((p)->tmp)
#define test_bit(flag,p) ((*(p))&bit(flag))
#define set_bit(flag,p) ((*(p))|=bit(flag))
#define atomic_inc(p) (++*(p))
#define list_first_entry(...) (abort(), (struct stripe_head *)NULL)
static void counted(void *p) {
    struct stripe_head *sh=p;
    assert(sh->count==1);
    sh->count--;
    logbook.callbacks++;
}
static void ops_complete_prexor(void *p) { logbook.callbacks++; }
#define ops_complete_check counted
#define ops_complete_reconstruct counted
#define ops_complete_compute counted
