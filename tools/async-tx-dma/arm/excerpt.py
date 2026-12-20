#!/usr/bin/env python3
"""Emit the small wiki attachment from checked, path-free receipts."""
import json
from pathlib import Path
import sys

from audit import DTB, sha


def summarize(reports):
    doc = dict(id="XOR-DMA-01", domain="ARM cross-build, TS-419P+, LCD Lab, Linux 6.12.119",
               physical=False, installable=False, profiles={}, receipt_sha256={})
    for key in ("inputs", "compare", "REF", "OFF", "ON"):
        f = reports/(key+".json")
        row = json.loads(f.read_text())
        doc["receipt_sha256"][f.name] = sha(f)
        if key == "inputs":
            doc["base"] = row["base"]
            continue
        if key == "compare":
            doc["config_changes"] = row["configs"]
            doc["changed_objects_off_on"] = row["off_on"]["sections"]
            continue
        imported = row["abi"]["kernel/crypto/async_tx/async_tx.ko"]["imports"]
        entry = dict(ethernet="historical" if key == "REF" else "C2 probe-free",
                     zImage=row["output"]["arch/arm/boot/zImage"],
                     module_tree_bytes=row["module_bytes"],
                     async_tx_dma=row["config"]["ASYNC_TX_DMA"],
                     channel_imports=sorted(set(imported) & {"dma_find_channel","dmaengine_get"}),
                     transport_matches_r4=row["transport_matches_r4"])
        if key != "REF":
            boot = row["boot"]
            entry.update(generic_dtb=row["output"][DTB], uImage=boot["assembled"]["revival-direct.uImage"],
                         kernel_slot_free_bytes=boot["kernel_slot_margin"],
                         seven_block_prefix_free_bytes=boot["prefix_margin"],
                         minimal_rootfs1_free_bytes=boot["rootfs1_margin"],
                         transport=row["transport"], external_module_trial=row["external_trial"],
                         intree_trial=row["intree_trial"])
        doc["profiles"][key] = entry
    return doc


if __name__ == "__main__":
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2, sort_keys=True))
