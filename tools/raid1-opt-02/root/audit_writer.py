#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reduce private USB rehearsal receipts. Never export consoles or media."""
import argparse
import json
from pathlib import Path

from rehearsal import RUNNER, digest, p1, read, require, rescue96

ROUTE = ("LDMIA", "LDMIA-R", "LDMIA-R-U", "LDMIA-U", "C4")


def audit(path):
    reports, edges = {}, []
    for tag in ROUTE:
        row = json.loads(read(path / (tag + ".verify.json")))
        require(row["variant"] == tag, "variant")
        where = path / (tag + ".json") if tag in p1.P1 else path / tag / "p1.json"
        report = json.loads(read(where, row["p1_json"]))
        require(row["p1"] == report["p1"] == p1.P1.get(tag, row["p1"]), "p1 receipt")
        require(report["rollback"] == p1.P1["REF"] and report["installed"] is False, "baseline")
        reports[tag] = row
    require(len({r["modules_json"] for r in reports.values()}) == 1, "same module build")
    require(len({r["p1"] for r in reports.values()}) == len(ROUTE), "distinct roots")
    for idx, (old, new) in enumerate(zip(ROUTE, ROUTE[1:]), 2):
        folder = path / ("edge-" + str(idx))
        raw = read(folder / "rescue96.json")
        receipt = json.loads(raw)
        lines = read(folder / "console.log", receipt["console"]).decode(errors="replace").splitlines()
        require(receipt["runner"] == RUNNER and receipt["rootfs1"] == p1.RAM and
                receipt["kernel"] == rescue96.ZIMAGE and receipt["original_test"] == rescue96.TEST and
                receipt["runtime"]["usb-release-rescue.arm"] == rescue96.WRITER and
                receipt["guest_test"] == "84f07dd44c5bdf2fe3f639e2112bcfb93f4e6c0821845adcf28671c86fb32dc5",
                "writer inputs")
        if not edges:
            runtime = receipt["runtime"]
        require(runtime == receipt["runtime"] and receipt["signed_for_device"] is False and
                receipt["guest_started"] is True, "guest only")
        require(receipt["initial_final_p1"] == reports[old]["p1"] and
                receipt["variant_p1"] == reports[new]["p1"], "edge")
        require(receipt["verdict"].endswith("rolled back by ARM926 rescue, with identical p2 and GPT"),
                "host readback")
        require(lines.count("PASS verified system image staged in RAM") ==
                lines.count("PASS p1 readback, p2 contents and both GPT windows") ==
                receipt["verified_writes"] == 2, "staging and writer readback")
        require(lines.count("Revival USB: release signature verification failed") ==
                receipt["rejected_ed25519"] == 1 and sum("USB partition is in use" in s for s in lines) ==
                receipt["rejected_mounted_p2"] == 2, "negative controls")
        edges.append(dict(route=[old, new, old], receipt=digest(raw), console=receipt["console"],
                          verified_writes=2, rejected_mounted_p2=2, rejected_ed25519=1))
    return dict(runner=RUNNER, runtime=runtime, p1=reports, edges=edges, signed_for_device=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    print(json.dumps(audit(cli.parse_args().archive), indent=2, sort_keys=True))
