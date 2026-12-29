"""Temporary built-in UP test. One md0, never inspect task identity."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from control import once,verified

root=Path(sys.argv[1])
p=root/"fs/iomap/direct-io.c"
s=verified(p,"1444f44a895f928a45b0924e854b81edc71367ceb80c830b724364c8c2286c80")
s=once(s,"struct iomap_dio {","""extern void mark08(int delta);
struct iomap_dio {
	bool seen08;""")
s=once(s,"dio->submit.waiter = current;","dio->seen08 = false;\n\tdio->submit.waiter = current;")
s=once(s,"WRITE_ONCE(dio->submit.waiter, NULL);","""if (waiter != current && is_sync_kiocb(iocb) &&
		    !(dio->flags & IOMAP_DIO_WRITE) &&
		    file_inode(iocb->ki_filp)->i_sb->s_dev == MKDEV(9, 0)) {
			dio->seen08 = true;
			mark08(1);
		}
		WRITE_ONCE(dio->submit.waiter, NULL);""")
s=once(s,"__set_current_state(TASK_RUNNING);\n\t}\n\n\treturn dio;","""__set_current_state(TASK_RUNNING);
		if (dio->seen08)
			mark08(-1);
	}

	return dio;""")
p.write_text(s)
p=root/"drivers/md/md.c"
s=verified(p,"9b396cf390c7fcf4b814f4d13a4ce35b7cf489fb8c8a6cb505a4f02d3bed88ac")
key="void step08(struct task_struct *p, unsigned int k, unsigned int v);"
s=once(s,key,"""static atomic_t owed08 = ATOMIC_INIT(0);
void mark08(int delta);
void mark08(int delta)
{
	int n = atomic_add_return(delta, &owed08);
	log08(delta > 0 ? 60 : 61, n);
}
"""+key)
s=once(s,"unsigned int cap08 = 0;","""unsigned int cap08 = 0, credit08 = 1;
	u32 time08 = 0, avg08 = 0, best08 = 0, last08 = 0;""")
s=once(s,"pass08 <= 14","pass08 <= 16")
s=once(s,"if (pass08 == 13)","if (pass08 == 13 || pass08 == 16)")
s=once(s,"due08 = io_sectors + cap08;","""if (pass08 == 15 || pass08 == 16) {
							u32 now = ktime_get_ns() >> 10;
							u32 count = (baseline08 - last08) >> 8;

							if (time08 && count) {
								u32 gap = min_t(u32, (now - time08) / count, 16384);
								avg08 = avg08 ? (7 * avg08 + gap + 4) >> 3 : gap;
								if (!best08 || avg08 < best08)
									best08 = avg08;
								if (2 * avg08 >= 3 * best08) {
									if (credit08 > 1)
										credit08--;
								} else if (credit08 < 4) {
									credit08++;
								}
							}
							time08 = now;
							last08 = baseline08;
							cap08 = credit08 * 128;
							log08(55, avg08);
						}
						due08 = io_sectors + cap08;""")
s=once(s,"if (pass08 == 4 && mddev->gendisk)","""log08(62, atomic_read(&owed08));
					if (pass08 == 17 && atomic_read(&owed08) > 0 &&
					    !test_bit(MD_RECOVERY_INTR, &mddev->recovery))
						yield();
					if (pass08 == 4 && mddev->gendisk)""")
p.write_text(s)
