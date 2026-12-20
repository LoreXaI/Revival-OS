"""Materialise only as separate experiments. Test the actual bin update function."""
import difflib
from pathlib import Path
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "guards"))
from split import once, DRIVER
from score import score

hist = (here / "hist.c").read_text()
for name in ["R1", "R1B"]:
    source = (Path(sys.argv[1]) / (name + ".c")).read_text()
    extra = "" if name == "R1" else ", bool use_napi"
    arg = "" if name == "R1" else ", use_napi"
    a = source.index("static struct sk_buff *mem01_get_skb(")
    b = source.index("/* tx ***", a)
    s = source[a:b]
    s = once(s, "int *size" + extra + ")", "int *size" + extra +
             ",\n\t\t\t\t     int *fallback, int *error)")
    s = once(s, "\t\tskb = netdev_alloc_skb", "\t\t(*fallback)++;\n\t\tskb = netdev_alloc_skb")
    s = once(s, "if (!skb)\n\t\treturn NULL;", "if (!skb) {\n\t\t*error = 1;\n\t\treturn NULL;\n\t}")
    s = once(s, "dev_kfree_skb_any(skb);", "*error = 2;\n\t\tdev_kfree_skb_any(skb);")
    s = once(s, "int refilled = 0;", "int refilled = 0, fallback = 0, error = 0;")
    s = once(s, "&size" + arg + ");", "&size" + arg + ", &fallback, &error);")
    s = once(s, "\t\t\treturn refilled;", "\t\t\tgoto record;")
    s = once(s, "\treturn refilled;", "record:\n\tif (net_eq(dev_net(mp->dev), &init_net))\n"
             "\t\tcount_refill(mp->dev->ifindex, refilled, budget, fallback, error);\n\treturn refilled;")
    result = source[:a] + hist + "\n" + s + source[b:]
    patch = "".join(difflib.unified_diff(source.splitlines(True), result.splitlines(True),
                                         "a/" + DRIVER, "b/" + DRIVER))
    dst = here / (name + "-hist.patch")
    if "--emit" in sys.argv:
        dst.write_text(patch)
    elif dst.read_text() != patch:
        raise ValueError(name)
with tempfile.TemporaryDirectory() as work:
    c = Path(work) / "bins.c"
    c.write_text("#include <limits.h>\n#include <assert.h>\n#include <stdio.h>\ntypedef unsigned long long u64;\n"
                 + "#define CONFIG_PREEMPT_NONE 1\n#define DEFINE_SPINLOCK(x) int x\n#define spin_lock_bh(x) ((void)(x))\n#define spin_unlock_bh(x) ((void)(x))\n"
                 + hist[:hist.index("static int refill_select")] + """
int main(void) {
    count_refill(3,1,1,0,0);
    refill_target=3;
    count_refill(4,1,1,0,0);
    for (int n=0; n<=16; n++) count_refill(3,n,16,0,0);
    count_refill(3,0,16,1,1);
    count_refill(3,2,16,0,2);
    count_refill(3,128,INT_MAX,128,0);
    for (int n=0; n<=17; n++) {
        assert(bins[n].calls == 1u+(n==0 || n==2));
        assert(bins[n].full == (n==16));
        assert(bins[n].full_napi == (n==16));
        assert(bins[n].open == (n==17));
        assert(bins[n].attempts == (unsigned)(n==17 ? 128 : n==2 ? 5 : n==0 ? 1 : n));
        struct refill_bin b = bins[n];
        printf("%d %llu %llu %llu %llu %llu %llu %llu %llu\\n", n,
               b.calls,b.open,b.full,b.fallback,b.alloc_fail,b.map_fail,b.attempts,b.full_napi);
    }
    assert(bins[0].alloc_fail==1 && bins[0].fallback==1);
    assert(bins[2].map_fail==1 && bins[17].fallback==128);
}
""")
    subprocess.run(["cc", "-Wall", "-Werror", c, "-o", c.with_suffix("")], check=True)
    sample = subprocess.check_output([c.with_suffix("")], text=True)
    result = score(sample)
    if result["selected_path_arm_words_saved"] != 99 or result["calls"] != 20:
        raise ValueError(result)
    try:
        score(sample.split("\n", 1)[1])
    except ValueError:
        pass
    else:
        raise ValueError("short capture accepted")
