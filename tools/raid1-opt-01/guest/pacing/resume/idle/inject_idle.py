"""Only on disposable copies of v6 RAMP. Never wait for user activity."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from control import once,verified

p=Path(sys.argv[1])/"drivers/md/md.c"
s=verified(p,"2876eb080a37ebaa9003a49be930d23bacfb9c8f71823d2bcdba64a2b1e1cbec")
s=once(s,"bool use08;", """bool use08;
	unsigned int cap08 = 0;
	unsigned long baseline08 = 0;
	sector_t due08 = 0;""")
key="if (pass08 == 4 && mddev->gendisk)"
s=once(s,key,"""if (pass08 >= 10 && pass08 <= 14 && mddev->gendisk &&
					    !test_bit(MD_RECOVERY_INTR, &mddev->recovery)) {
						if (pass08 == 13)
							poll08(mddev, normal_io_events);
						baseline08 = part_stat_read_accum(mddev->gendisk->part0, sectors);
						cap08 = pass08 == 11 ? 256 : 128;
						due08 = io_sectors + cap08;
						log08(50, cap08);
					}
					"""+key)
key="if (probe08 && action == ACTION_CHECK) {\n\t\t\tif (o8.n"
s=once(s,key,"""if (cap08 && io_sectors >= due08) {
			struct block_device *v = mddev->gendisk->part0;
			bool progressed = part_stat_read_accum(v, sectors) != baseline08;

			log08(51, cap08 | progressed);
			if (mddev->degraded || (pass08 == 12 && progressed)) {
				cap08 = 0;
			} else {
				if (atomic_read(&mddev->recovery_active) > cap08 - 128) {
					log08(52, cap08);
					blk_flush_plug(&plug, false);
					if (pass08 != 14)
						wait_event(mddev->recovery_wait,
							atomic_read(&mddev->recovery_active) <= cap08 - 128 ||
							test_bit(MD_RECOVERY_INTR, &mddev->recovery));
					log08(53, atomic_read(&mddev->recovery_active));
				}
				if (test_bit(MD_RECOVERY_INTR, &mddev->recovery))
					break;
				if (pass08 == 12 && cap08 == 128 &&
				    part_stat_read_accum(v, sectors) == baseline08) {
					cap08 = 256;
					due08 = io_sectors + 128;
				} else {
					cap08 = 0;
				}
			}
		}

		"""+key)
p.write_text(s)
