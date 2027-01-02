"""Validate the public installation extract against the release kit."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent

def load(path):
    return json.loads((here / path).read_bytes())

def check(ok):
    if not ok:
        raise ValueError("inconsistent evidence")

record = load("operation.json")
pins = record["raw_sha256"]
kit = load("../arm-v1/kit.json")
check(hashlib.sha256((here/"../arm-v1/kit.json").read_bytes()).hexdigest() == pins["kit"])
firmware = record["firmware"]
check(firmware["p1_sha256"] == kit["p1"] == kit["return_p1"])
check(firmware["fdt_sha256"] == kit["dtb"])
check(firmware["kernel_notes_sha256"] == kit["artifacts"]["notes"])
check(record["nor"]["rootfs1_final_sha256"] == kit["rootfs"])
check(firmware["gpt_equal"] and firmware["p2_uuid_equal"] and not firmware["usb_write"])
check(record["nor"]["identical_readbacks"] == 2 and record["nor"]["temporary_tftp_removed"])
storage = record["storage"]
check(storage["md_KiB"] == 128 and storage["bbl"]["status"] == "clear")
check(storage["smart_journal_unchanged"] == 4 and storage["members_same"])
for stage in ("before", "after"):
    check(storage[stage]["smart-long"]["members"] == ["passed", "passed"])
print(firmware["profile"], "MD128, SMART 2/2, BBL clear")
