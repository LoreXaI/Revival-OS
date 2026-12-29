"""Instrument one consenting synchronous test submitter on the disposable UP guest."""
from pathlib import Path
import sys
import launch
from control import once,verified

def inject(tree):
    path=tree/"drivers/md/md.c"
    md=verified(path,"2876eb080a37ebaa9003a49be930d23bacfb9c8f71823d2bcdba64a2b1e1cbec")
    md=once(md,"static bool record08;", """#include <linux/sched/stat.h>
static bool record08, track08, turn08;
static struct task_struct *reader08;""")
    k="if (p == prod08)"
    md=once(md,k,"""if (turn08 && k == 3)
		log08(42, p == reader08 ? 1 : p == prod08 ? 2 :
		      strstr(p->comm, "raid1") ? 3 : !p->pid ? 4 : 5);
	"""+k)
    k="if (record08 && bio_op(bio) == REQ_OP_READ)"
    md=once(md,k,"""if (track08 && !reader08 && bio_op(bio) == REQ_OP_READ &&
	    bio->bi_iter.bi_size == 131072 && !strcmp(current->comm, "timeline"))
		reader08 = get_task_struct(current);
	"""+k)
    md=once(md,"if ((bits & 6) || !(bits & 1))","if (pass08 == 4 && ((bits & 6) || !(bits & 1)))")
    k="use08 = gate08 && HZ == 100 && action == ACTION_CHECK &&"
    md=once(md,k,"""track08 = pass08 >= 5 && pass08 <= 9 && action == ACTION_CHECK &&
		mddev->level == 1 && mddev->raid_disks == 2 &&
		!mddev->degraded && !mddev->bitmap;
	"""+k)
    k="if (pass08 == 4 && mddev->gendisk)"
    md=once(md,k,"""if (track08 && mddev->gendisk &&
					    !test_bit(MD_RECOVERY_INTR, &mddev->recovery)) {
						int result = 0;
						bool alone = single_task_running();

						log08(40, alone | (reader08 ? 2 : 0));
						turn08 = true;
						switch (pass08) {
						case 6: result = cond_resched(); break;
						case 7: schedule(); break;
						case 8: if (!alone) yield(); break;
						case 9:
							if (reader08)
								result = yield_to(reader08, false);
							break;
						}
						turn08 = false;
						log08(41, result < 0 ? 2 : !!result);
						poll08(mddev, normal_io_events);
					}
					"""+k)
    md=once(md,"record08 = false;","""record08 = false;
	track08 = false;
	if (reader08) {
		put_task_struct(reader08);
		reader08 = NULL;
	}""")
    path.write_text(md)

def matrix(mode):
    rows=[("native",200000,probe,0,launch.shared,4,post)
          for post in (0,5,6,7,8,9) for probe in (0,1)]
    return rows if mode=="start" else rows[::-1]

if __name__=="__main__":
    if sys.argv[1]=="build":
        inject(Path(sys.argv[2]))
    else:
        launch.matrix=matrix
        pin=Path(__file__).with_name("target.sha256").read_text().splitlines()[-1].split()[0]
        launch.run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),"target",pin,("C4",))
