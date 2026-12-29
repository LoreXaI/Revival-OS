"""Generate disposable guest instrumentation only on top of LDMIA-U."""
from pathlib import Path
md=Path("linux/drivers/md")
src=Path("original")
def once(s, needle, replacement):
    assert s.count(needle)==1,needle
    return s.replace(needle,replacement)

probe=r'''
#include <linux/ktime.h>
#include <linux/interrupt.h>
void opt_count(int event, unsigned int size, unsigned int flags, u64 first, u64 last, u64 empty);
#define OPT_PUT(ev, flags, call) do { \
	unsigned int flags_ = (flags); \
	u64 a_, b_, c_; \
	a_ = ktime_get_ns(); b_ = ktime_get_ns(); \
	call; c_ = ktime_get_ns(); \
	opt_count(ev, 0, flags_, b_, c_, b_-a_); \
} while (0)
#define OPT_CACHE(b) (!!((b)->bi_opf & REQ_ALLOC_CACHE))
static inline struct bio *opt_clone(int event, struct block_device *dev,
		struct bio *src, gfp_t gfp, struct bio_set *bs)
{
	u64 a = ktime_get_ns(), b = ktime_get_ns();
	struct bio *result = bio_alloc_clone(dev, src, gfp, bs);
	u64 c = ktime_get_ns();

	if (result)
		opt_count(event, result->bi_iter.bi_size,
			  OPT_CACHE(result), b, c, b-a);
	return result;
}
'''
core=r'''
struct opt_counter {
	u64 ns, empty;
	unsigned int calls, cache, task, hard, soft;
	unsigned int bin[8];
};
static struct opt_counter opt_rows[6];
void opt_count(int event, unsigned int size, unsigned int flags, u64 first, u64 last, u64 empty)
{
	struct opt_counter *r = &opt_rows[event];
	unsigned long state;
	local_irq_save(state);
	r->ns += last - first;
	r->empty += empty;
	r->calls++;
	r->cache += flags;
	if (in_task()) r->task++;
	else if (in_hardirq()) r->hard++;
	else r->soft++;
	r->bin[size == 0 ? 0 : min(7, max(1, (int)fls(size-1)-11))]++;
	local_irq_restore(state);
}
EXPORT_SYMBOL_GPL(opt_count);
static int opt_show(struct seq_file *m, void *v)
{
	struct opt_counter snap[6];
	unsigned long flags;
	int i, j;
	local_irq_save(flags);
	memcpy(snap, opt_rows, sizeof(snap));
	local_irq_restore(flags);
	for (i = 0; i < 6; i++) {
		struct opt_counter *p = snap+i;
		seq_printf(m,"OPT %d %u %u %u %u %u %llu %llu",i,p->calls,p->task,p->hard,p->soft,p->cache,p->ns,p->empty);
		for (j=0; j<8; j++) seq_printf(m," %u",p->bin[j]);
		seq_putc(m,'\n');
	}
	return 0;
}
'''
s=(src/'md.c').read_text()
s=once(s,'static int __init md_init(void)',core+'\nstatic int __init md_init(void)')
s=once(s,'\tmd_geninit();','\tmd_geninit();\n\tproc_create_single("opt_io",0400,NULL,opt_show);')
s=once(s,'bio_alloc_clone(bdev, *bio,','opt_clone(2, bdev, *bio,')
s=once(s,'bio_put(bio);\n\tbio_endio(orig_bio);','OPT_PUT(3, OPT_CACHE(bio), bio_put(bio));\n\tbio_endio(orig_bio);')
s=once(s,'static void md_end_clone_io(struct bio *bio)\n{',probe+'\nstatic void md_end_clone_io(struct bio *bio)\n{')
(md/'md.c').write_text(s)
s=(src/'raid1.c').read_text()
s=s.replace('bio_alloc_clone(', 'opt_clone(4, ')
s=once(s,'#include "md.h"','#include "md.h"\n'+probe)
for name in ['*bio','to_put']:
    s=once(s,f'bio_put({name});',f'OPT_PUT(5, OPT_CACHE({name}), bio_put({name}));')
s=s.replace('mempool_free(r1_bio, &conf->r1bio_pool);','OPT_PUT(1, 0, mempool_free(r1_bio, &conf->r1bio_pool));')
s=once(s,'r1_bio = mempool_alloc(&conf->r1bio_pool, GFP_NOIO);','''u64 a = ktime_get_ns(), b = ktime_get_ns();
	r1_bio = mempool_alloc(&conf->r1bio_pool, GFP_NOIO);
	opt_count(0, bio->bi_iter.bi_size, 0, b, ktime_get_ns(), b-a);''')
(md/'raid1.c').write_text(s)
