# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the extracted C2 RX path and Linux page_pool split helpers on a host."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from fragments import generate, once, HERE
from verify import section

BASE = HERE.parent / "driver"


def sensitivity():
    sizes = json.loads((BASE/"truesize.json").read_text())["truesize"]
    delta = sizes["split_hypothesis"] - sizes["R0"]
    saved = sizes["R0"] - sizes["R3_copy"]
    cuts = {str(r):str(Fraction(delta) / (delta + r*saved))
            for r in (Fraction(1,10), 1, 10)}
    pinned = {}
    for k, seq in {"alternating":[1,0]*64, "grouped":[1]*64+[0]*64}.items():
        pinned[k] = sum(max(seq[i:i+2]) for i in range(0,128,2))
    return dict(pre_gro_fraction_by_relative_life=cuts, pinned_pages_for_64_of_128=pinned)


def helpers(linux):
    src = (linux / "net/core/page_pool.c").read_text()
    h = (linux / "include/net/page_pool/helpers.h").read_text()
    return "".join((
        section(h, "static inline void page_pool_fragment_netmem(", "/**"),
        section(h, "static inline long page_pool_unref_netmem(", "static inline long page_pool_unref_page("),
        section(src, "static netmem_ref page_pool_drain_frag(", "static void page_pool_empty_ring("),
    ))


def stubs(pairs):
    src = "#define dma_get_cache_alignment() 32\n" + (BASE/"shim.h").read_text()
    if not pairs:
        return src
    src = once(src, section(src, "struct page_pool {", "static struct page_pool *page_pool_create("),
               '#include "pool.h"\n')
    src = once(src, section(src, "static struct page *page_pool_dev_alloc_pages(", "struct sk_buff {"), "")
    src = once(src, "params->offset==32 && params->max_len==ALIGN(g->skb_size,32)",
               "params->offset==0 && params->max_len==4096")
    src = once(src, "pool->retired=true;", "page_pool_free_frag(pool);\n\t\tpool->retired=true;")
    src = once(src, "if (records[i].base == ptr) return true;", """
    {
        if (records[i].base == ptr) return true;
        if (records[i].pool) {
            uintptr_t offset = (uintptr_t)ptr-(uintptr_t)records[i].base;
            if (offset==32 || offset==2080) return true;
        }
    }""")
    src = once(src, section(src, "struct page *p=addr;", "if (fail_metadata)"), """
    struct page *p=virt_to_page(addr);
    assert(size==2048 && (p->acquired & (1u<<(offset_in_page(addr)/2048))));
    """)
    return once(src, "s->head+3840", "s->head+1792")


def test(pairs):
    src = (BASE/"host.c").read_text()
    # Independent assertions above, below, and exactly at each copy threshold.
    src = once(src, "inject(1,128,OK);", """
    for (unsigned len=MEM01_COPYBREAK-1; len<=MEM01_COPYBREAK+1; len++) {
        unsigned before=napi_allocations;
        inject(1,len,OK);
        drain();
        assert(napi_allocations-before==(len<=MEM01_COPYBREAK));
    }
    inject(1,MEM01_COPYBREAK,OK);""")
    if not pairs:
        return src
    src = once(src, "int main(void)", '#include "probe.h"\nint main(void)')
    src = once(src, "assert(!active_maps);", "assert(!active_maps);\n\tpool_fail=false;\n\tprobe();")
    src = once(src, "assert(!!q->pool == (mtu==3772));", "assert(!q->pool);")
    src = once(src, "assert(port.skb_size==1536);", """assert(port.skb_size==1536);
    assert(active_maps==64 && pages_out==64);
    for (int i=0;i<128;i++) {
        assert(offset_in_page(q->rx_buf[i])==(i%2)*2048);
        assert(q->rx_desc_area[i].buf_ptr==(uintptr_t)q->rx_buf[i]+32);
        assert(q->rx_desc_area[i].buf_size==1536);
    }""")
    # Odd fragment count. The first replacement uses the spare second half.
    src = once(src, "inject(8,1500,OK);\n\tfail_alloc = 4;", "inject(8,1500,OK);\n\tfail_alloc = 2;")
    return once(src, "inject(1,1500,OK);\n\tfail_map", "inject(2,1500,OK);\n\tfail_map")


def check(tree, tmp, kind, cut):
    pairs = kind.startswith("R4")
    src = next(generate(tree, kind))[2]
    selected = [
        section(src, "struct rx_queue {", "struct tx_queue {"),
        stubs(pairs),
        section(src, "/* MEM-01. ", "/* tx ***"),
        section(src, "static int rxq_init(", "static int txq_init("),
        section(src, "static int mv643xx_eth_refill_turn(", "static int mv643xx_eth_collect_events("),
        section(src, "static int mv643xx_eth_poll(", "static inline void oom_timer_wrapper"),
        section(src, "static void port_start(", "static int mv643xx_eth_ioctl("),
        section(src, "static int mv643xx_eth_change_mtu(", "static void mv643xx_eth_tx_timeout("),
    ]
    extract = "".join(selected)
    (tmp / "extract.h").write_text(extract)
    (tmp / "host.c").write_text(test(pairs))
    cmd = [os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
           "-Wno-sign-compare", "-Wno-unused-parameter", "-Wno-unused-function",
           "-O1", "-fno-omit-frame-pointer", "-no-pie", "-fsanitize=address,undefined",
           "-fno-sanitize-recover=all", "-I", str(tmp), "-I", str(HERE),
           "-DR3" if cut else "-DR2", "-o", str(tmp / "check"), str(tmp / "host.c")]
    if cut:
        cmd.append(f"-DMEM01_COPYBREAK={cut}")
    subprocess.run(cmd, check=True)
    stats = json.loads(subprocess.check_output([tmp / "check"], timeout=15,
                                               env=dict(os.environ, ASAN_OPTIONS="detect_leaks=1")))
    return dict(extract_sha256=sha256(extract.encode()).hexdigest(), **stats)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    cli.add_argument("linux", type=Path)
    args = cli.parse_args()
    with TemporaryDirectory() as work:
        tmp = Path(work)
        h = helpers(args.linux)
        (tmp/"linux_frag.h").write_text(h)
        results = {f"{kind}-{cut}":check(args.tree, tmp, kind, cut)
                   for kind in ("R4", "R4C", "R3C")
                   for cut in ((0,) if kind == "R4" else (64, 96, 128, 192, 256, 384, 512))}
    reference = json.loads((BASE/"host.json").read_text())["results"]["R0"]
    for row in results.values():
        for key in ("frames", "checksum"):
            if row[key] != reference[key]:
                raise RuntimeError(f"mismatch {key}")
    print(json.dumps(dict(kind="host_extract", analytical=sensitivity(),
                          helpers_sha256=sha256(h.encode()).hexdigest(),
                          results=results), sort_keys=True, indent=2))
