"""Second, separate guest only. Do not mix markers with the primary panel."""
from hashlib import sha256
from pathlib import Path
import sys

p=Path(sys.argv[1])/"drivers/md/md.c"
s=p.read_text()
if sha256(s.encode()).hexdigest()!="52df7dd0ce8925bd2a9305387e75d99c0e8b64c6ab9eeb1ab71dced31289a378":
    raise ValueError("primary source")


def replace(key,value):
    global s
    if s.count(key)!=1:
        raise ValueError(key)
    s=s.replace(key,value)


replace("o8.issue[o8.n] = ktime_get_ns();","""if (defer_ml)
					log08(85, plug.rq_count);
				o8.issue[o8.n] = ktime_get_ns();""")
replace("static void poll08(","static bool poll08(")
replace("""	if ((mlmask >> bits) & 1) {
		ny08++;
		yield();
	}""","""	return (mlmask >> bits) & 1;""")
replace("bool use08;", """bool use08;
	bool defer_ml = false, ceded_ml = false;
	sector_t last_ml = 0;""")
replace("log08(5, o8.n);","""log08(5, o8.n);
				log08(80, atomic_read(&mddev->recovery_active));""")
replace("poll08(mddev, normal_io_events, demand, io_sectors);","""if (poll08(mddev, normal_io_events, demand, io_sectors)) {
							if (pass08 == 31) {
								defer_ml = true;
							} else if (pass08 != 30 || !ceded_ml ||
								   io_sectors - last_ml > 512) {
								last_ml = io_sectors;
								ceded_ml = true;
								ny08++;
								log08(81, io_sectors / 128);
								yield();
								log08(82, io_sectors / 128);
							}
						}""")
key="if (last_check + window > io_sectors || j == max_sectors) {"
replace(key, """if (defer_ml) {
			defer_ml = false;
			if (j < max_sectors && action == ACTION_CHECK && !skipped && sectors == 128 &&
			    !mddev->degraded && mddev->level == 1 && mddev->raid_disks == 2 &&
			    !mddev->bitmap && mddev->gendisk &&
			    !test_bit(MD_RECOVERY_INTR, &mddev->recovery)) {
				ny08++;
				log08(86, atomic_read(&mddev->recovery_active));
				log08(83, plug.rq_count);
				log08(84, !list_empty(&plug.cb_list));
				log08(81, io_sectors / 128);
				yield();
				log08(82, io_sectors / 128);
			}
		}

		"""+key)
p.write_text(s)

q=p.with_name("raid1.c")
if sha256(q.read_bytes()).hexdigest()!="0f2bffff1718fc36e1a50b48544e9ba55e4c695066c527b00138862a4f77f713":
    raise ValueError("primary module")
s=q.read_text().replace("rml_v[30]", "rml_v[32]").replace("u64 v[30];","u64 v[32];")
replace("i < 30; i++","i < 32; i++")
replace("i == 29 ?","i == 31 ?")
replace("""if (atomic_read(&conf->nr_waiting[idx]))
		schedule_timeout_uninterruptible(1);""","""if (atomic_read(&conf->nr_waiting[idx])) {
		u64 begin = ktime_get_ns();

		schedule_timeout_uninterruptible(1);
		rml_v[30]++;
		rml_v[31] += ktime_get_ns() - begin;
	}""")
q.write_text(s)
