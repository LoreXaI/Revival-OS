"""Supplementary guest observer for a single healthy RAID1. No control decisions."""
from pathlib import Path
import sys
from control import once


def instrument(s):
    k="static int raise_barrier(struct r1conf *conf, sector_t sector_nr)\n{"
    s=once(s,k,"""/* UP synthetic guest. Cumulative, read only across idle edges. */
static unsigned long watch08[12];
module_param_array(watch08, ulong, NULL, 0400);
""" + k + """
	u64 enter = ktime_get_ns();
	unsigned int depth08;""")
    k="\tatomic_inc(&conf->barrier[idx]);"
    s=once(s,k,k+"""
	depth08 = atomic_read(&conf->barrier[idx]);
	watch08[0]++;
	if (atomic_read(&conf->nr_pending[idx]))
		watch08[1]++;
	if (depth08 >= RESYNC_DEPTH)
		watch08[2]++;
	if (conf->array_frozen)
		watch08[3]++;
	if (depth08 > watch08[4])
		watch08[4] = depth08;""")
    k="\tatomic_inc(&conf->nr_sync_pending);"
    s=once(s,k,k+"""
	{
		unsigned long dt = (unsigned long)((ktime_get_ns() - enter) >> 10);
		watch08[5] += dt;
		if (dt > watch08[6])
			watch08[6] = dt;
		if (dt >= 977)
			watch08[7]++;
	}""")
    k="\tatomic_dec(&conf->barrier[idx]);\n\tatomic_dec(&conf->nr_sync_pending);"
    s=once(s,k,k+"\n\twatch08[8]++;")
    a,b=s.split("static bool wait_read_barrier(",1)
    k="\tif (!READ_ONCE(conf->array_frozen))\n\t\treturn ret;"
    b=b.replace(k,"""	watch08[9]++;
	if (atomic_read(&conf->barrier[idx]))
		watch08[10]++;
"""+k+"\n\twatch08[11]++;",1)
    if "watch08[11]" not in b:
        raise ValueError("read")
    return a+"static bool wait_read_barrier("+b


if __name__=="__main__":
    path=Path(sys.argv[1])/"drivers/md/raid1.c"
    path.write_text(instrument(path.read_text()))
