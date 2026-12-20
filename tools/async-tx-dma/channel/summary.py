#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Produce a whitelisted wiki attachment from the complete, reviewed channel results."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import check_output


SELECT = ("page", "skip-copy", "RAID5-3", "RAID5-4", "RAID5-RMW", "RAID5-missing",
          "raid5-check-P", "PQ-gen", "PQ-check", "Q-only-check", "D+Q", "D+D", "D+P",
          "existing-compatible-dependency", "two-providers-one-cpu",
          "partial-after-submit", "persistent-XOR-refusal")
FIELDS = ("maps", "submitted", "done", "failed", "CPU_XOR", "CPU_PQ", "CPU_recov")
HERE = Path(__file__).resolve().parent


def need(cond):
    if not cond:
        raise ValueError("unmatched evidence")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def summary(folder, revision):
    need(re.fullmatch(r"[a-f0-9]{40}", revision))
    path = folder/"report.json"
    evidence = json.loads(path.read_bytes())
    for name in ("run.py","extract.py","provider.h","stripe.h","cases.h"):
        pinned = check_output(["git","show",f"{revision}:tools/async-tx-dma/channel/{name}"], cwd=HERE)
        need(sha256(pinned).hexdigest()==evidence["scripts"][name])
    result = dict(campaign="XOR-DMA-01", schema="channel-summary-v1", source=revision,
                  kernel="6.12.119", report_sha256=digest(path),
                  origin="LCD ARM static analysis and host C fixture, 4 KiB pages, one logical CPU",
                  limits="No CPU timing, IRQ, cache coherency or NAS execution. Synthetic provider.",
                  physical_MD=None, performance=None, fit_allowed=False,
                  columns=list(FIELDS)+["outcome"], units="counts per scenario and outcome label", profiles={})
    for side in ("OFF","ON"):
        item = evidence["profiles"][side]
        tsv=folder/(side+".tsv")
        need(digest(tsv)==item["test_sha256"])
        with tsv.open() as f:
            rows={row["case"]:row for row in csv.DictReader(f, delimiter="\t")}
        need(len(rows)==item["cases"]==42)
        config=item["config_sha256"]
        need(re.fullmatch(r"[a-f0-9]{64}",config))
        selected={}
        for name in SELECT:
            row=rows[name]
            need(row["profile"]==side)
            need(row["outcome"] in ("ok","panic-intercepted-no-retry","guard-stop-no-progress"))
            selected[name]=[int(row[k]) for k in FIELDS]+[row["outcome"]]
        arm=item["arm"]["crypto/async_tx/async_tx"]["calls"]
        has_call="dma_find_channel" in arm.get("__async_tx_find_channel",[])
        need(has_call==(side=="ON"))
        result["profiles"][side]=dict(config_sha256=config,test_sha256=digest(tsv),
                                     arm_lookup_relocation=has_call, total_cases=len(rows),
                                     selected=selected)
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("revision", help="full Git source commit pinned at acquisition")
    args=cli.parse_args()
    print(json.dumps(summary(args.folder,args.revision),sort_keys=True,indent=2))
