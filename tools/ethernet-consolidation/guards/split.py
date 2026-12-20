# SPDX-License-Identifier: GPL-2.0-or-later
"""Functional split of the pinned ETH-H patch. Output in a new directory."""
from argparse import ArgumentParser
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

DRIVER = "drivers/net/ethernet/marvell/mv643xx_eth.c"
C2 = "7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d"


def once(s, before, after):
    if s.count(before) != 1:
        raise ValueError(f"source mismatch {before!r}")
    return s.replace(before, after)


def retry(s):
    mark = "mp = container_of(napi, struct mv643xx_eth_private, napi);"
    s = once(s, mark, mark + """
	/* NETPOLL must not cancel the sole outstanding RX allocation retry. */
	if (unlikely(!budget && mp->oom))
		return 0;""")
    s = once(s, "\t\tif (skb == NULL) {\n\t\t\tmp->oom = 1;", """		if (skb == NULL) {
			mp->work_rx_refill |= 1 << rxq->index;
			mp->oom = 1;""")
    s = once(s, "\tnapi_enable(&mp->napi);", """	mp->work_rx = 0;
	mp->work_rx_refill = 0;
	mp->oom = 0;
	napi_enable(&mp->napi);""")
    timer = """	if (mp->oom) {
		mp->rx_oom.expires = jiffies + (HZ / 10);
		add_timer(&mp->rx_oom);
	}

"""
    s = once(s, timer, "")
    return once(s, "\tport_start(mp);\n\n\twrlp(mp, INT_MASK_EXT,",
                "\tport_start(mp);\n\n" + timer + "\twrlp(mp, INT_MASK_EXT,")


def dma(s):
    s = once(s, "int size;\n\n\t\tskb = netdev_alloc_skb", "int size;\n\t\tdma_addr_t dma;\n\n\t\tskb = netdev_alloc_skb")
    a = s.index("\t\tsize = skb_end_pointer(skb)")
    b = s.index("\t\trx_desc->buf_size = size;", a)
    s = s[:a] + "\t\trx_desc->buf_ptr = dma;\n" + s[b:]
    s = once(s, "\t\trefilled++;", """		size = skb_end_pointer(skb) - skb->data;
		dma = dma_map_single(mp->dev->dev.parent, skb->data, size,
				     DMA_FROM_DEVICE);
		if (dma_mapping_error(mp->dev->dev.parent, dma)) {
			dev_kfree_skb_any(skb);
			mp->work_rx_refill |= 1 << rxq->index;
			mp->oom = 1;
			goto oom;
		}

		refilled++;""")
    s = once(s, "\t\t\tdev_consume_skb_any(rxq->rx_skb[i]);", """			struct rx_desc *desc = &rxq->rx_desc_area[i];

			dma_unmap_single(mp->dev->dev.parent, desc->buf_ptr,
					 desc->buf_size, DMA_FROM_DEVICE);
			dev_consume_skb_any(rxq->rx_skb[i]);
			rxq->rx_skb[i] = NULL;""")
    return once(s, "kfree(rxq->rx_skb);", "kfree(rxq->rx_skb);\n\trxq->rx_skb = NULL;")


def lengths(s):
    s = once(s, "stats->rx_bytes += byte_cnt - 2;",
             "if (byte_cnt >= 2)\n\t\t\tstats->rx_bytes += byte_cnt - 2;")
    return once(s, "\t\tskb_put(skb, byte_cnt - 2 - 4);", """		if (unlikely(byte_cnt < ETH_HLEN + 6 || byte_cnt > rx_desc->buf_size))
			goto err;

		skb_put(skb, byte_cnt - 2 - 4);""")


def apply(s, patch, reverse=False):
    with TemporaryDirectory() as work:
        target = Path(work) / DRIVER
        target.parent.mkdir(parents=True)
        target.write_text(s)
        opts = ["patch", "-s", "-p1", "--batch", "--fuzz=0", "-R" if reverse else "-N"]
        subprocess.run(opts, input=patch.read_bytes(), cwd=work, check=True)
        return target.read_text()


def series(c2, mem, dest):
    if sha256(c2.read_bytes()).hexdigest() != C2:
        raise ValueError("unexpected C2 source")
    dest.mkdir()
    r0 = c2.read_text()
    h1 = retry(r0)
    h2 = dma(h1)
    h3 = lengths(h2)
    result = dict(R0=r0, H1=h1, H2=h2, H3=h3)
    for k in ("H", "R1", "R1B"):
        patch = mem / "patches" / (k + ".patch")
        result[k] = apply(r0, patch)
        if apply(result[k], patch, True) != r0:
            raise ValueError(f"cannot revert {k}")
    delta = mem / "patches/H-to-R1.patch"
    if apply(result["H"], delta) != result["R1"] or apply(result["R1"], delta, True) != result["H"]:
        raise ValueError("R1 standalone and cumulative results differ")
    for start, end, name in (("R0", "H1", "H1"), ("H1", "H2", "H2"), ("H2", "H3", "H3"),
                             ("H3", "H", "H4"), ("H", "R1B", "H-to-R1B")):
        before, after = result[start], result[end]
        patch = dest / (name + ".patch")
        patch.write_text("".join(unified_diff(before.splitlines(True), after.splitlines(True),
                                              "a/" + DRIVER, "b/" + DRIVER)))
        if apply(before, patch) != after or apply(after, patch, True) != before:
            raise ValueError(f"patch mismatch {name}")
    for k, s in result.items():
        (dest / (k + ".c")).write_text(s)
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for name in ("c2", "mem", "dest"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    series(args.c2, args.mem, args.dest)
