# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate one independent MEM-01 change. Read-only input, unified diff on stdout."""
import argparse
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
MODULE = Path("drivers/net/ethernet/marvell")
DRIVER = MODULE / "mv643xx_eth.c"
KCONFIG = MODULE / "Kconfig"
VARIANTS = ("H", "R1", "R2", "R3")


def once(src, before, after):
    if src.count(before) != 1:
        raise ValueError(f"unexpected source near {before!r}")
    return src.replace(before, after)


def edit(src, variant):
    if variant not in VARIANTS or "TX_CREDIT = 64, TX_QUANTUM = 16, REFILL_CREDIT = 64" not in src:
        raise ValueError("need C2 with native TX and refill credits")
    pp = variant in ("R2", "R3")
    helpers = ""
    if pp:
        src = once(src, "#include <net/tso.h>", "#include <net/tso.h>\n#include <net/page_pool/helpers.h>")
        helpers = once((HERE/"pool.c.inc").read_text(), "@COPY@\n",
                       (HERE/"copy.c.inc").read_text() if variant == "R3" else "")
    src = once(src, "struct sk_buff **rx_skb;",
               "void **rx_buf;" + ("\n\tstruct page_pool *pool;" if pp else ""))
    src = src.replace("rxq->rx_skb", "rxq->rx_buf")
    marker = "static int rxq_process(struct rx_queue *rxq, int budget)"
    a, b = src.index(marker), src.index("static int rxq_refill(")
    c = src.index("/* tx ***", b)
    rx = src[a:b]
    rx = once(rx, "struct sk_buff *skb;", "struct sk_buff *skb;\n\t\tvoid *buf;")
    rx = once(rx, "skb = rxq->rx_buf", "buf = rxq->rx_buf")
    rx = once(rx, """		dma_unmap_single(mp->dev->dev.parent, rx_desc->buf_ptr,
				 rx_desc->buf_size, DMA_FROM_DEVICE);""", ("""		if (rxq->pool) {
			mem01_take_page(rxq, buf, rx_desc);
			skb = NULL;
		} else """ if pp else "\t\t") + """{
			dma_unmap_single(mp->dev->dev.parent, rx_desc->buf_ptr,
					 rx_desc->buf_size, DMA_FROM_DEVICE);
			skb = buf;
		}""")
    rx = once(rx, "stats->rx_bytes += byte_cnt - 2;",
              "if (byte_cnt >= 2)\n\t\t\tstats->rx_bytes += byte_cnt - 2;")
    check = """		if (unlikely(byte_cnt < ETH_HLEN + 6 || byte_cnt > rx_desc->buf_size))
			goto err;

"""
    if pp:
        check += """		if (rxq->pool) {
			skb = mem01_build(rxq, buf, byte_cnt - 6);
			if (!skb) {
				stats->rx_dropped++;
				continue;
			}
		}

"""
        rx = once(rx, "\t\tdev_kfree_skb(skb);", """		if (rxq->pool)
			page_pool_put_full_page(rxq->pool, buf, false);
		else
			dev_kfree_skb(skb);""")
    rx = once(rx, "\t\tskb_put(skb, byte_cnt - 2 - 4);", check+"\t\tskb_put(skb, byte_cnt - 2 - 4);")
    alloc = (HERE / ("r1.c.inc" if variant == "R1" else "h.c.inc")).read_text()
    refill = (HERE/"refill.c.inc").read_text()
    refill = once(refill, "@ALLOC@\n", alloc)
    refill = once(refill, "@REFILL@", ("""		if (rxq->pool)
			buf = mem01_get_page(rxq, &dma, &size);
		else
			""" if pp else "\t\t")+"buf = mem01_get_skb(mp, &dma, &size);")
    src = src[:a] + helpers + rx + refill + "\n" + src[c:]

    if pp:
        init = "rx_desc = rxq->rx_desc_area;"
        src = once(src, init, "mem01_pool_init(rxq);\n\t"+init)
    release = """			struct rx_desc *desc = &rxq->rx_desc_area[i];

"""
    release += ("""			if (rxq->pool) {
				struct page *page = rxq->rx_buf[i];

				mem01_take_page(rxq, page, desc);
				page_pool_put_full_page(rxq->pool, page, false);
			} else """ if pp else "\t\t\t") + """{
				dma_unmap_single(mp->dev->dev.parent, desc->buf_ptr,
						 desc->buf_size, DMA_FROM_DEVICE);
				dev_consume_skb_any(rxq->rx_buf[i]);
			}
			rxq->rx_buf[i] = NULL;"""
    src = once(src, "\t\t\tdev_consume_skb_any(rxq->rx_buf[i]);", release)
    cleanup = ("\tpage_pool_destroy(rxq->pool);\n\trxq->pool = NULL;\n" if pp else "")
    src = once(src, "\tkfree(rxq->rx_buf);", cleanup+"\tkfree(rxq->rx_buf);\n\trxq->rx_buf = NULL;")
    src = once(src, "\tnapi_enable(&mp->napi);", """	mp->work_rx = 0;
	mp->work_rx_refill = 0;
	mp->oom = 0;
	napi_enable(&mp->napi);""")
    # Keep an initial allocation failure pending. Do not arm the timer if
    assignment = "mp = container_of(napi, struct mv643xx_eth_private, napi);"
    src = once(src, assignment, assignment + """
	/* NETPOLL must not cancel the sole outstanding RX allocation retry. */
	if (unlikely(!budget && mp->oom))
		return 0;""")
    # a later queue setup fails and tears the port down.
    timer = """	if (mp->oom) {
		mp->rx_oom.expires = jiffies + (HZ / 10);
		add_timer(&mp->rx_oom);
	}

"""
    src = once(src, timer, "")
    return once(src, "\tport_start(mp);\n\n\twrlp(mp, INT_MASK_EXT,",
                "\tport_start(mp);\n\n"+timer+"\twrlp(mp, INT_MASK_EXT,")


def generate(tree, variant):
    expected = {
        "7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d",
        "53f8dc298bc90f03d8c0438df4fcbed4a4ee242ee7c215b40ec565a09914c189",
        "1ea0a2e6038205049f20f0c94a60b6ce6f51312d8aba36b4d6f517139fa17544",
    }
    if sha256((tree/DRIVER).read_bytes()).hexdigest() not in expected:
        raise ValueError("unapproved driver")
    if sha256((tree/KCONFIG).read_bytes()).hexdigest() != "92b04ea5e7c69c6fb1380cc71f3337d3ccd1870305a76036f3bde50cee67c9b2":
        raise ValueError("unapproved Kconfig")
    source = (tree/DRIVER).read_text()
    yield DRIVER,source,edit(source,variant)
    if variant in ("R2","R3"):
        k = (tree/KCONFIG).read_text()
        anchor = "config MV643XX_ETH\n"
        head, rest = k.split(anchor)
        stanza,tail = rest.split("\nconfig MVMDIO\n")
        yield KCONFIG,k,head+anchor+once(stanza,"\tselect MVMDIO\n",
                "\tselect MVMDIO\n\tselect PAGE_POOL\n")+"\nconfig MVMDIO\n"+tail


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree",type=Path)
    cli.add_argument("variant",choices=VARIANTS)
    args = cli.parse_args()
    for path,before,after in generate(args.tree,args.variant):
        sys.stdout.writelines(unified_diff(before.splitlines(True),after.splitlines(True),
                                           "a/"+str(path),"b/"+str(path)))
