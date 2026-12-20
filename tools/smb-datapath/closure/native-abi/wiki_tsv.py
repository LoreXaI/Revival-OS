#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate the offline H extract from both verified SIM-06 blocks."""
import csv
from io import StringIO
import sys
import export_h as h
import report


def render(root):
    output = StringIO()
    writer = csv.writer(output,delimiter="\t",lineterminator="\n")
    writer.writerow(["session_id","run_id","arm","status","unstarted_in_session","integrity","negotiated_read_B","batch_KiB",
                     "nfs_offer_MiB_s","useful_ns","smb_B","nfs_B","smb_MiB_s","nfs_MiB_s","total_MiB_s",
                     "smb_first_progress_ns","smb_max_pause_ns","dashboard_p95_ns","dashboard_count",
                     "dashboard_errors","counter_span_ns","counter_busy_ns","idle_ns","manifest_sha256"])
    for name in h.SCREENS:
        folder=root/name
        digest=h.sha((folder/"manifest.json").read_bytes())
        rows=h.load(folder)
        screen=report.screen(rows)
        for row,obs in zip(rows,screen["observations"],strict=True):
            p=row["closure"]["plan"]
            h.require(row["provider"] is None and not p["observed"] and p["offer"]==8, "timed profile")
            rates=[format(obs["metrics"][k+"_mib_s"],".6f") for k in ("smb","nfs","total")] if "metrics" in obs else [""]*3
            duration=None
            if row["counter_start_ns"] is not None and row["counter_end_ns"] is not None:
                duration=row["counter_end_ns"]-row["counter_start_ns"]
            writer.writerow([name,row["run_id"],p["arm"],row["status"],screen["unstarted"],row["integrity"],row["negotiated_read_bytes"],
                             p["kib"] or None,p["offer"],row["useful_ns"],row["smb_bytes"],row.get("nfs_bytes"),*rates,
                             row.get("smb_first_progress_ns"),row["smb_max_pause_ns"],row["dashboard_p95_ns"],
                             row["dashboard_count"],row["dashboard_errors"],duration,row.get("counter_busy_ns"),row["idle_ns"],
                             digest])
    return output.getvalue().encode("ascii")


if __name__=="__main__":
    sys.stdout.buffer.write(render(h.HERE.parent/"sim06"))
