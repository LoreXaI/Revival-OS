"""Temporary built-in MD, UP only. Timeline of the two tasks and ordinary reads."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from control import once,verified

root=Path(sys.argv[1])
md=root/"drivers/md/md.c"
s=verified(md,"296c2046ba4841087d722f277983202b0a676efc563240211594a6d1dfeebf8b")
code=r"""
#ifdef CONFIG_SMP
#error opt08 requires UP
#endif
static bool record08;
static unsigned int pass08;
module_param(pass08, uint, 0600);
static struct task_struct *prod08;
static unsigned int count08;
static struct { u64 t; u32 kind, value; } ev08[16384];
static void log08(unsigned int k, unsigned int v)
{
	unsigned long flags;
	unsigned int i;
	if (!record08)
		return;
	local_irq_save(flags);
	i = count08++;
	if (i < ARRAY_SIZE(ev08)) {
		ev08[i].t = ktime_get_mono_fast_ns();
		ev08[i].kind = k;
		ev08[i].value = v;
	}
	local_irq_restore(flags);
}
void step08(struct task_struct *p, unsigned int k, unsigned int v);
void step08(struct task_struct *p, unsigned int k, unsigned int v)
{
	if (!record08)
		return;
	if (p == prod08)
		log08(k, v);
	else if (!strcmp(p->comm, "timeline"))
		log08(k+10, v);
}
void end08(struct bio *bio);
void end08(struct bio *bio)
{
	if (record08 && bio->bi_bdev && MAJOR(bio_dev(bio)) == 9 &&
	    bio_op(bio) == REQ_OP_READ)
		log08(15, 0);
}
"""
k="static void md_submit_bio(struct bio *bio)"
s=once(s,k,code+k)
k="if (mddev == NULL || mddev->pers == NULL)"
pos=s.index(k,s.index("static void md_submit_bio"))
s=s[:pos]+"""if (record08 && bio_op(bio) == REQ_OP_READ)
		log08(14, bio->bi_iter.bi_size);

	"""+s[pos:]
s=once(s,"o8.start = ktime_get_ns();","""o8.start = ktime_get_ns();
		count08 = 0;
		prod08 = current;
		record08 = true;""")
s=once(s,'seq_printf(s, "OBS',r'''seq_printf(s, "EVENTS %u\n", count08);
	for (i = 0; i < min(count08, 16384U); i++)
		seq_printf(s, "E %llu %u %u\n",ev08[i].t,ev08[i].kind,ev08[i].value);
	seq_printf(s, "OBS''')
k="atomic_sub(blocks, &mddev->recovery_active);"
s=once(s,k,k+"""
	if (record08 && !atomic_read(&mddev->recovery_active))
		log08(4, o8.m);""")
k="o8.drains++;"
s=once(s,k,k+"\n\t\t\t\tlog08(5, o8.n);")
a=s.index("wait_event(mddev->recovery_wait",s.index(k))
b=s.index(";",a)+1
s=s[:b]+"""
				log08(6, need_resched() ? 1 : 0);
				if (action == ACTION_CHECK && !mddev->degraded &&
				    mddev->level == 1 && mddev->raid_disks == 2 &&
				    !mddev->bitmap) {
					if (pass08 == 1)
						yield();
					if (pass08 == 2) {
						int x = cond_resched();
						log08(9, x);
					}
				}
				log08(7, pass08);"""+s[b:]
a=s.index("if (last_check + window")
b=s.index('pr_info("md: %s: %s %s.',a)
part=s[a:b]
for k in (20,22):
    part=part.replace("\n"+("\t"* (3 if k==20 else 2))+"cond_resched();",
        "\n\t\t{ int r; log08(%d, need_resched() ? 1 : 0); r = cond_resched(); log08(%d, r); }"%(k,k+1),1)
s=s[:a]+part+"record08 = false;\n\t"+s[b:]
md.write_text(s)
sched=root/"kernel/sched/core.c"
s=sched.read_text()
for k,line in (("trace_sched_wakeup(p);","step08(p, 1, 0);"),
               ("trace_sched_switch(preempt, prev, next, prev_state);",
                "step08(prev, 2, prev_state); step08(next, 3, 0);")):
    s=once(s,k,k+"\n\t{ extern void step08(struct task_struct *, unsigned int, unsigned int); "+line+" }")
sched.write_text(s)
bio=root/"block/bio.c"
k="blk_zone_bio_endio(bio);"
bio.write_text(once(bio.read_text(),k,k+"\n\t{ extern void end08(struct bio *); end08(bio); }"))
