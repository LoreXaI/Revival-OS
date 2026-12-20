# SPDX-License-Identifier: GPL-2.0-only
"""Assemble an ephemeral host TU from Linux source slices, with exact Kbuild switches."""
from hashlib import sha256
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def assemble(src, obj, work):
    pieces = []
    ledger = []
    def part(path, first, until, include=False):
        data = (src / path).read_text()
        start = data.index(first)
        stop = data.index(until, start)+(len(until) if include else 0)
        raw = data[start:stop]
        line = 1+data.count("\n", 0, start)
        ledger.append(dict(src=path, first=line, lines=len(raw.splitlines()),
                           sha256=sha256(raw.encode()).hexdigest()))
        pieces.extend([f'#line {line} "{path}"', raw])

    def fixture(name):
        pieces.append(f'#include "{name}"')

    dma = "include/linux/dmaengine.h"
    ah = "include/linux/async_tx.h"
    core = "drivers/dma/dmaengine.c"
    mv = "drivers/dma/mv_xor.c"
    at = "crypto/async_tx/"
    generated = (obj / "include/generated/autoconf.h").read_text()
    switches = [line for line in generated.splitlines() if re.match(
        r"#define CONFIG_(?:ASYNC_|DMA_ENGINE|ARCH_HAS_ASYNC_TX|MV_XOR)", line)]
    assert "#define CONFIG_DMA_ENGINE 1" in switches
    assert "#define CONFIG_ASYNC_TX_ENABLE_CHANNEL_SWITCH 1" in switches
    assert "#define CONFIG_MV_XOR 1" in switches
    assert not any("ARCH_HAS_ASYNC_TX" in line for line in switches)
    pieces.extend(switches)
    part(dma, "enum dma_transaction_type {", "/**\n * enum dma_transfer_direction")
    for enum in ["dma_ctrl_flags", "sum_check_bits", "sum_check_flags", "dmaengine_alignment"]:
        part(dma, "enum "+enum+" {", "\n};", True)
    part("drivers/dma/mv_xor.h", "#define MV_XOR_MIN_BYTE_COUNT", "\n\n")
    fixture("provider.h")
    part(core, "static bool dma_chan_is_local", "static int dma_device_satisfies_mask")
    part(core, "void dmaengine_get(void)\n{", "EXPORT_SYMBOL(dmaengine_get)")
    part(core, "struct dma_chan *dma_find_channel(", "EXPORT_SYMBOL(dma_find_channel)")
    part(core, "static bool device_has_all_tx_types(", "static int get_dma_id(")
    part(dma, "static inline bool dmaengine_check_align", "static inline bool is_dma_fill_aligned")
    part(dma, "#ifdef CONFIG_ASYNC_TX_DMA\n", "void dma_async_tx_descriptor_init(")
    part(dma, "static inline void async_tx_ack(", "#define dma_cap_set")
    part(ah, "enum async_tx_flags {", "#endif /* _ASYNC_TX_H_ */")
    part(mv, "static struct dma_async_tx_descriptor *\nmv_xor_prep_dma_xor(",
         "static void mv_xor_free_chan_resources")
    part(at+"async_tx.c", "#ifdef CONFIG_DMA_ENGINE", "MODULE_AUTHOR")
    part(at+"async_memcpy.c", "struct dma_async_tx_descriptor *\nasync_memcpy(", "MODULE_AUTHOR")
    part(at+"async_xor.c", "/* do_async_xor", "MODULE_AUTHOR")
    part(at+"async_pq.c", "static struct page *pq_scribble_page;", "static int __init async_pq_init")
    part(at+"async_raid6_recov.c", "struct dma_async_tx_descriptor *\nasync_raid6_2data_recov(",
         "MODULE_DESCRIPTION")
    part("drivers/md/raid5.c", "static struct dma_async_tx_descriptor *\nasync_copy_data(",
         "static void ops_complete_biofill")
    fixture("stripe.h")
    for fn in ["ops_run_compute5", "ops_run_prexor5"]:
        part("drivers/md/raid5.c", "static struct dma_async_tx_descriptor *\n"+fn+"(", "\n}\n", True)
    part("drivers/md/raid5.c", "static void\nops_run_reconstruct5(", "\n}\n", True)
    part("drivers/md/raid5.c", "static void ops_run_check_p(", "\n}\n", True)
    fixture("cases.h")
    unit = work/"lab.c"
    unit.write_text("\n".join(pieces)+"\n")
    return unit, dict(slices=ledger, switches=sorted(switches),
                      assembly_sha256=sha256(unit.read_bytes()).hexdigest())
