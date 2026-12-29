"""Insert read-only barrier observations in a disposable ARM926 guest copy.

Only one synthetic RAID1. Reset and snapshot while quiescent. Thirty unsigned
integers: three groups (raise, read, write) with calls, slow calls, wait ns,
min and max starting sector, first and last bucket index, already raised at
entry. Then six gate samples: raise waiting, pending, frozen, depth, write
barrier, write frozen. Causes may overlap. The MD group also observes another
sync request already holding this index. The close_sync sweep is excluded.
"""
import hashlib
from pathlib import Path
import sys

PINS = {
    "2b3105f8fdb2005a36ad3fe5dce3c1525f293bc583eb9a208144b06d148a8d00",
    "504c14e2e2d210b652c8172048d8334006d45ef74d13dceaa9f4307936bd5a52",
}

HELPERS = r'''
#if defined(CONFIG_SMP) || !defined(CONFIG_ARM) || !defined(CONFIG_PREEMPT_NONE)
#error RML guest requires nonpreemptible ARM UP
#endif
/* R-ML-01: no tracing during close_sync's sweep of all buckets. */
static u64 rml_v[30];

static int rml_reset(const char *val, const struct kernel_param *kp)
{
	unsigned long flags;

	if (!sysfs_streq(val, "0"))
		return -EINVAL;
	local_irq_save(flags);
	memset(rml_v, 0, sizeof(rml_v));
	local_irq_restore(flags);
	return 0;
}

static int rml_dump(char *buf, const struct kernel_param *kp)
{
	unsigned long flags;
	u64 v[30];
	int i, n = 0;

	local_irq_save(flags);
	memcpy(v, rml_v, sizeof(v));
	local_irq_restore(flags);
	for (i = 0; i < 30; i++)
		n += scnprintf(buf + n, PAGE_SIZE - n, "%llu%c",
			       (unsigned long long)v[i], i == 29 ? '\n' : ' ');
	return n;
}

static const struct kernel_param_ops rml_ops = {
	.set = rml_reset,
	.get = rml_dump,
};
module_param_cb(bstats, &rml_ops, NULL, 0600);

static void rml_touch(struct r1conf *conf, int base, sector_t sector, int idx)
{
	unsigned long flags;
	u64 *v = rml_v + base;

	local_irq_save(flags);
	if (!v[0]) {
		v[3] = sector;
		v[4] = sector;
		v[5] = idx;
	}
	v[0]++;
	v[3] = min_t(u64, sector, v[3]);
	v[4] = max_t(u64, sector, v[4]);
	v[6] = idx;
	v[7] += atomic_read(&conf->barrier[idx]) != 0;
	local_irq_restore(flags);
}

/*
 * Observe the kernel predicate under resync_lock. Start at its first
 * false evaluation, retain it across retries. The wall time also includes
 * wakeup, scheduling and lock reacquisition. No inference of CPU time.
 */
static inline bool rml_gate(bool open, u64 *start)
{
	if (!open && !*start)
		*start = ktime_get_ns();
	return open;
}

static inline void rml_finish(int base, u64 *start, bool *seen)
{
	if (*start) {
		rml_v[base + 2] += ktime_get_ns() - *start;
		if (!*seen)
			rml_v[base + 1]++;
		*seen = true;
		*start = 0;
	}
}

'''


def once(text, key, new):
    if text.count(key) != 1:
        raise ValueError(f"unexpected anchor {key!r}")
    return text.replace(key, new)


def transform(src):
    if hashlib.sha256(src.encode()).hexdigest() not in PINS:
        raise ValueError("expected REF or C4 for Linux 6.12.119-opt01")
    src = once(src, '#include "md-bitmap.h"', '#include "md-bitmap.h"\n' + HELPERS)
    src = once(src, 'static bool _wait_barrier(struct r1conf *conf, int idx, bool nowait)',
               'static bool _wait_barrier(struct r1conf *conf, int idx, bool nowait, bool sample)')
    src = once(src, '_wait_barrier(conf, idx, false);', '_wait_barrier(conf, idx, false, false);')
    src = once(src, 'return _wait_barrier(conf, idx, nowait);',
               'rml_touch(conf, 16, sector_nr, idx);\n\treturn _wait_barrier(conf, idx, nowait, true);')
    for key, base in (("int raise_barrier", 0), ("bool _wait_barrier", 16),
                      ("bool wait_read_barrier", 8)):
        a = src.index("static " + key + "(")
        b = src.index("\n}", a)
        part = src[a:b]
        decl = "\tu64 begin_rml = 0;\n\tbool seen_rml = false;"
        if base != 16:
            decl += f"\n\n\trml_touch(conf, {base}, sector_nr, idx);"
        part = part.replace("\n\n", "\n" + decl + "\n\n", 1)
        search = 0
        for n in range(2 if not base else 1):
            ident = "\t\t" if base else "\t"
            name = "wait_event_lock_irq(conf->wait_barrier,"
            i = part.index(ident + name, search)
            cond = i + len(ident + name)
            lock = part.index("conf->resync_lock);", cond)
            comma = part.rindex(",", cond, lock)
            end = lock + len("conf->resync_lock);")
            reason = ""
            if not base and not n:
                reason = "\trml_v[24] += atomic_read(&conf->nr_waiting[idx]) != 0;\n"
            elif not base:
                reason = ("\trml_v[25] += atomic_read(&conf->nr_pending[idx]) != 0;\n"
                          "\trml_v[26] += !!conf->array_frozen;\n"
                          "\trml_v[27] += atomic_read(&conf->barrier[idx]) >= RESYNC_DEPTH;\n")
            elif base == 16:
                reason = ("\t\tif (sample) {\n"
                          "\t\t\trml_v[28] += atomic_read(&conf->barrier[idx]) != 0;\n"
                          "\t\t\trml_v[29] += !!conf->array_frozen;\n\t\t}\n")
            body = (reason + part[i:cond] + " rml_gate((" + part[cond:comma]
                    + "), &begin_rml)" + part[comma:end] + "\n" + ident
                    + ("if (sample)\n\t\t\t" if base == 16 else "")
                    + f"rml_finish({base}, &begin_rml, &seen_rml);")
            part = part[:i] + body + part[end:]
            search = i + len(body)
        src = src[:a] + part + src[b:]
    return src


if __name__ == "__main__":
    path = Path(sys.argv[1]) / "drivers/md/raid1.c"
    path.write_text(transform(path.read_text()))
