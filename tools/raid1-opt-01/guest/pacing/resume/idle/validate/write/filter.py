from pathlib import Path
import sys
p=Path(sys.argv[1])/"drivers/md/md.c"
s=p.read_text()
for a,b in [('static void poll08(','''static unsigned int nd08, ny08, nr08, nw08, base_read08;
module_param(nd08,uint,0400);
module_param(ny08,uint,0400);
module_param(nr08,uint,0400);
module_param(nw08,uint,0400);
static void poll08('''),('if (pass08 != 18 && ((bits & 6) || !(bits & 1)))\n\t\tyield();','''if (pass08 != 18 && ((bits & 6) || !(bits & 1))) {
		ny08++;
		yield();
	}'''),('md_sync_may_continue(mddev, action, &normal_io_events, true);','''md_sync_may_continue(mddev, action, &normal_io_events, true);
	if (action == ACTION_CHECK && mddev->gendisk) {
		nd08 = ny08 = nr08 = nw08 = 0;
		base_read08 = part_stat_read(mddev->gendisk->part0, sectors[STAT_READ]);
	}'''),('if ((pass08 == 4 || pass08 == 18) && mddev->gendisk)\n\t\t\t\t\t\tpoll08(mddev, normal_io_events);','''if (mddev->gendisk) {
						struct block_device *v = mddev->gendisk->part0;
						unsigned int rd = part_stat_read(v, sectors[STAT_READ]);
						bool demand = rd != base_read08 ||
							part_stat_local_read_cpu(v, in_flight[READ], 0) > 0;
						nd08++;
						nr08 += demand;
						nw08 += part_stat_local_read_cpu(v, in_flight[WRITE], 0) > 0;
						base_read08 = rd;
						if (pass08 == 4 || (pass08 == 19 && demand))
							poll08(mddev, normal_io_events);
					}''')]:
    assert s.count(a)==1
    s=s.replace(a,b)
p.write_text(s)
