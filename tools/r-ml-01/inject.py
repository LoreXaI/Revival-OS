from pathlib import Path
import sys
p=Path(sys.argv[1])/"drivers/md/md.c"
s=p.read_text()
a=s.index("static void poll08(")
b=s.index("static bool md_sync_may_continue",a)
poll=s[a:b]
head=poll[:poll.index("if (record08) {")]
s=s[:a]+"""static unsigned int mlmask, mlpos, mlstate[512];
module_param(mlmask,uint,0600);
module_param_array(mlstate,uint,&mlpos,0400);
"""+head.replace("baseline)","baseline, bool rd, unsigned long sectors)",1).replace("u64 begin = record08 ? ktime_get_ns() : 0;","")+"""
	bits |= (unsigned int)rd << 3;
	if (part_stat_local_read_cpu(volume, in_flight[WRITE], 0) > 0)
		bits |= 16;
	if (mlpos < ARRAY_SIZE(mlstate))
		mlstate[mlpos++] = (sectors/128 << 5) | bits;
	if ((mlmask >> bits) & 1) {
		ny08++;
		yield();
	}
}

"""+s[b:]
s=s.replace("nd08 = ny08 = nr08 = nw08 = 0;", "mlpos = nd08 = ny08 = nr08 = nw08 = 0;")
# Eliminate alternative actions on the only decision path.
a=s.index("if (pass08 >= 10 && pass08 <= 16")
b=s.index("log08(7, pass08);",a)
s=s[:a]+"""if (mddev->gendisk && !test_bit(MD_RECOVERY_INTR, &mddev->recovery)) {
						struct block_device *v = mddev->gendisk->part0;
						unsigned int rd = part_stat_read(v, sectors[STAT_READ]);
						bool demand = rd != base_read08 ||
							part_stat_local_read_cpu(v, in_flight[READ], 0) > 0;
						base_read08 = rd;
						poll08(mddev, normal_io_events, demand, io_sectors);
					}
				}
				"""+s[b:]
a=s.index("if (cap08 && io_sectors")
b=s.index("if (probe08 && action == ACTION_CHECK)",a)
s=s[:a]+s[b:]
a=s.index("unsigned int cap08 =")
b=s.index("sector_t due08 = 0;",a)+len("sector_t due08 = 0;")
s=s[:a]+s[b:]
p.write_text(s)
