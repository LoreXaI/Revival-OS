"""Compile the SATA-00 formatter with host stubs. Check its output in diag.py."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from diag import compare

PATCH = Path(__file__).resolve().parents[5] / "kernel/experiments/sata-mv/SATA-00-diagnostics.patch"

STUBS = """
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define BUILD_BUG_ON(x) _Static_assert(!(x), "bad")
#define MV_MAX_Q_DEPTH 32
#define max(a,b) ((a)>(b)?(a):(b))
#define spin_lock_irqsave(x,y) (y=0)
#define spin_unlock_irqrestore(x,y) ((void)y)
#define kmalloc(n,f) malloc(n)
#define kfree(p) free(p)
#define sysfs_emit_at(b,i,...) snprintf((b)+(i),4096-(i),__VA_ARGS__)
#define sysfs_emit(b,...) sysfs_emit_at(b,0,__VA_ARGS__)
#define ata_shost_to_port(x) (x)
#define ata_port_is_dummy(ap) 0
#define class_to_shost(dev) ((dev)->ap)
typedef unsigned long long u64;
typedef unsigned int u32;
static unsigned diag = 1;
"""
DEVICES = """
struct mv_host_priv { struct mv_host_diag diag; };
struct mv_port_priv { struct mv_port_diag diag; };
struct ata_host { struct mv_host_priv *private_data; };
struct ata_port { struct ata_host *host; struct mv_port_priv *private_data; unsigned port_no; };
struct device { struct ata_port *ap; };
struct device_attribute {};
"""
PROBE = """
int main(void)
{
    struct mv_host_priv h = {0};
    struct mv_port_priv p = {0};
    struct ata_host host = {&h};
    struct ata_port ap = {&host, NULL, 2};
    struct device dev = {&ap};
    struct mv_time times = {0};
    char buf[4096];
    u64 bounds[] = {5000,10000,20000,50000,100000,250000,500000,1000000,10000000};
    for (unsigned i = 0; i < ARRAY_SIZE(bounds); i++) {
        mv_time_add(&times, bounds[i]);
        mv_time_add(&times, bounds[i]+1);
    }
    assert(times.count == 18 && times.max_ns == 10000001);
    for (unsigned i = 0; i < 10; i++)
        assert(times.bins[i] == ((i == 0 || i == 9) ? 1 : 2));

    assert(mv_diag_show(&dev, NULL, buf) == -ENODEV);
    ap.private_data = &p;
    assert(mv_diag_show(&dev, NULL, buf) > 0);
    printf("%s---\\n", buf);
    mv_time_add(&h.diag.irq, 20000);
    mv_time_add(&h.diag.irq, 60000);
    mv_time_add(&h.diag.gap, 150000);
    mv_time_add(&p.diag.service, 5000);
    mv_time_add(&p.diag.service, 8000);
    mv_time_add(&p.diag.gap, 149999);
    p.diag.batch[1] = p.diag.batch[2] = 1;
    for (int i = 1; i <= 3; i++) {
        mv_time_add(&p.diag.issue, 3000);
        p.diag.depth[i] = 1;
        p.diag.cmd[0]++;
    }
    assert(mv_diag_show(&dev, NULL, buf) > 0);
    fputs(buf, stdout);
    memset(&h, 0xff, sizeof(h));
    memset(&p, 0xff, sizeof(p));
    ssize_t n = mv_diag_show(&dev, NULL, buf);
    assert(n == 3247 && (size_t)n == strlen(buf));
}
"""


class Formatter(unittest.TestCase):
    def test_patch(self):
        added = "\n".join(line[1:] for line in PATCH.read_text().splitlines()
                          if line.startswith("+"))
        types = added[added.index("struct mv_time {"):added.index("struct mv_port_diag\tdiag;")]
        functions = added[added.index("static void mv_time_add("):added.index("static DEVICE_ATTR_RO")]
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "probe"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror", "-x", "c", "-", "-o", exe],
                           input=STUBS + types + DEVICES + functions + PROBE, text=True, check=True)
            result = compare(*subprocess.check_output([exe], text=True).split("---\n"))
        self.assertEqual(result["cmd"]["ncq"], 3)
        self.assertEqual(result["irq_ns"]["sum_ns"], 80000)
        self.assertEqual(result["host_gap_ns"]["count"], 1)
        self.assertEqual(result["batch"]["count"], 2)
        self.assertEqual(result["batch"]["sum"], 3)


if __name__ == "__main__":
    unittest.main()
