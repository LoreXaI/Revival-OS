# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone C2 patch for RX page pairs. Reuse verified guards and Kconfig."""
import argparse
from difflib import unified_diff
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "driver"))
from render import DRIVER, generate as baseline, once

VARIANTS = ("R4", "R4C", "R3C")
LIMIT = """#ifndef MEM01_COPYBREAK
#define MEM01_COPYBREAK 128
#endif
#if MEM01_COPYBREAK < 64 || MEM01_COPYBREAK > 512
#error "MEM01_COPYBREAK must be between 64 and 512"
#endif

"""


def adjustable(src):
    src = once(src, "if (frame <= 128)", "if (frame <= MEM01_COPYBREAK)")
    return once(src, "#ifndef MEM01_POOL_SIZE", LIMIT + "#ifndef MEM01_POOL_SIZE")


def pairs(src, variant):
    copy = ""
    if variant == "R4C":
        copy = (HERE.parent / "driver/copy.c.inc").read_text()
        copy = once(copy, "page_address(page)", "buf")
    helpers = once((HERE / "pairs.c.inc").read_text(), "@COPY@\n", copy)
    start = src.index("/* MEM-01. One pool")
    stop = src.index("static int rxq_process(", start)
    src = src[:start] + helpers + "\n" + src[stop:]
    src = once(src, "#include <net/page_pool/helpers.h>",
               "#include <linux/mm.h>\n#include <net/page_pool/helpers.h>")
    src = once(src, "mem01_get_page(rxq, &dma, &size)", "mem01_get_frag(rxq, &dma, &size)")
    src = once(src, "mem01_take_page(rxq, buf, rx_desc);", "mem01_take_frag(rxq, buf);")
    src = once(src, "page_pool_put_full_page(rxq->pool, buf, false);",
               "page_pool_put_full_page(rxq->pool, virt_to_page(buf), false);")
    src = once(src, """				struct page *page = rxq->rx_buf[i];

				mem01_take_page(rxq, page, desc);
				page_pool_put_full_page(rxq->pool, page, false);""",
               """				void *buf = rxq->rx_buf[i];

				mem01_take_frag(rxq, buf);
				page_pool_put_full_page(rxq->pool,
							virt_to_page(buf), false);""")
    return src


def generate(tree, variant):
    if variant not in VARIANTS:
        raise ValueError("expected R4, R4C or R3C")
    for path, before, after in baseline(tree, "R3" if variant == "R3C" else "R2"):
        if path == DRIVER:
            if variant != "R3C":
                after = pairs(after, variant)
            else:
                guard = "if (params.offset + params.max_len > SKB_WITH_OVERHEAD(PAGE_SIZE))"
                after = once(after, guard, """if (NET_IP_ALIGN != 2 || MEM01_PAD % SMP_CACHE_BYTES ||
	    dma_get_cache_alignment() > SMP_CACHE_BYTES ||
	    params.offset + params.max_len > SKB_WITH_OVERHEAD(PAGE_SIZE))""")
            if variant.endswith("C"):
                after = adjustable(after)
        yield path, before, after


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    cli.add_argument("variant", choices=VARIANTS)
    args = cli.parse_args()
    for path, before, after in generate(args.tree, args.variant):
        sys.stdout.writelines(unified_diff(before.splitlines(True), after.splitlines(True),
                                           "a/" + str(path), "b/" + str(path)))
