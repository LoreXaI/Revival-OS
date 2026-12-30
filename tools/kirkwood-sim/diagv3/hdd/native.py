# SPDX-License-Identifier: GPL-3.0-or-later
"""Project an already approved dose from A. No inference of device phases."""
from math import isfinite
import re


def totals(*, source_sha256, elapsed_ns, delivered_B, busy_ms_MiB, reads, sectors):
    def natural(n):
        return type(n) is int and n >= 0
    if not re.fullmatch("[0-9a-f]{64}", source_sha256):
        raise ValueError("unbound source")
    if (not all(natural(x) for x in (elapsed_ns, delivered_B, *reads, *sectors))
            or not elapsed_ns or not delivered_B or delivered_B % 2**20
            or len(reads) != 2 or len(sectors) != 2
            or any(bool(r) != bool(s) or s < r for r, s in zip(reads, sectors))
            or sum(sectors) * 512 < delivered_B
            or type(busy_ms_MiB) not in (int, float)
            or not isfinite(busy_ms_MiB) or busy_ms_MiB < 0):
        raise ValueError("invalid totals")
    n = delivered_B // 2**20
    return dict(source_sha256=source_sha256, elapsed_ns=elapsed_ns,
                delivered_B=delivered_B, MiB_s=n * 10**9 / elapsed_ns,
                busy_ms_MiB=busy_ms_MiB, reads=reads, sectors=sectors,
                member_reads_MiB=sum(reads) / n,
                mean_request_KiB=sum(sectors) / (2 * sum(reads)),
                overlap_ns=None, seek=None, completion_order=None, fit_allowed=False)


def from_dose(dose):
    """Only for an admitted, drained dose inside an independently validated block."""
    if dose["errors"] != []:
        raise ValueError("excluded dose")
    drained = dose["drained"]
    fields = {k: [drained[d][k] for d in ("rd0", "rd1")] for k in ("reads", "sectors")}
    if sum(fields["sectors"]) != drained["md0"]["sectors"]:
        raise ValueError("inconsistent MD sectors")
    row = totals(source_sha256=dose["source_sha256"], elapsed_ns=dose["elapsed_ns"],
                 delivered_B=dose["delivered_B"], busy_ms_MiB=dose["values"]["busy_ms_MiB"],
                 **fields)
    row["ra_KiB"] = dose["ra_KiB"]
    row["second_ms"] = dose["values"].get("second_ms")
    return row
