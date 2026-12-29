from pathlib import Path
p=Path("drivers/md/md.c")
s=p.read_text()
def repl(a,b):
    global s
    if s.count(a)!=1:
        raise ValueError(a)
    s=s.replace(a,b)
repl("static atomic_t owed08",'''void worker08(unsigned int k, unsigned int v);
void worker08(unsigned int k, unsigned int v) { log08(k, v); }
EXPORT_SYMBOL_GPL(worker08);
static atomic_t owed08''')
repl('if (p == prod08)','if (!strcmp(p->comm,"md0_raid1")) log08(k+30,v);\n\tif (p == prod08)')
repl("ev08[16384]","ev08[32768]")
repl("min(count08, 16384U)","min(count08, 32768U)")
repl("record08 = true;", "record08 = true;\n\t\tlog08(39, jiffies);")
repl("schedule_timeout(ticks);","{ log08(40, ticks); schedule_timeout(ticks); log08(41, jiffies); }")
repl("msleep(500);\n\t\t\t\tgoto repeat;", "log08(42, jiffies); msleep(500); log08(43, jiffies);\n\t\t\t\tgoto repeat;")
p.write_text(s)
p=Path("drivers/md/raid1.c")
s=p.read_text()
repl('static void raid1d(struct md_thread *thread)\n{','extern void worker08(unsigned int, unsigned int);\nstatic void raid1d(struct md_thread *thread)\n{')
repl('cond_resched();\n\t\tif (mddev->sb_flags','worker08(34, cond_resched());\n\t\tif (mddev->sb_flags')
repl('schedule_timeout_uninterruptible(1);','{ worker08(35, jiffies); schedule_timeout_uninterruptible(1); worker08(36, jiffies); }')
repl('sync_request_write(mddev, r1_bio);','{ worker08(37, r1_bio->sector); sync_request_write(mddev, r1_bio); worker08(38, 0); }')
p.write_text(s)
