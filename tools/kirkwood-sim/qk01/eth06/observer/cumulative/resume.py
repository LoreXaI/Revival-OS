# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate a between-pairs restart from externally verified receipts.

This offline check never launches a transfer. The caller verifies the underlying
logs, the no-load path, file inventory, independent cleanup and profile equality.
"""
import re
from .compact import ORDER, replay


def remaining(prefix, stop):
    """Preserve the complete chronological prefix and keep the original draw."""
    if type(prefix) is not list or type(stop) is not dict:
        raise ValueError("receipt type")
    k = stop.get("completed")
    if type(k) is not int or k != len(prefix) or k % 2 or not 0 <= k < 2*len(ORDER):
        raise ValueError("not a complete consecutive prefix of pairs")
    if any(stop.get(key) is not True for key in
           ("before_dispatch", "independent_return", "profile_preserved")):
        raise ValueError("unconfirmed stop, return or profile")
    if any(type(stop.get(key)) is not int or stop[key] != 0
           for key in ("frames", "gets", "payloads")):
        raise ValueError("work started or uncertain")
    if stop.get("position") != [k//2 + 1, 1] or any(
            type(n) is not int for n in stop["position"]):
        raise ValueError("position mismatch")
    pins = prefix + [stop.get("failed_manifest"), stop.get("recovery_manifest")]
    if any(type(h) is not str or not re.fullmatch("[0-9a-f]{64}", h)
           or h == "0"*64 for h in pins) or len(set(pins)) != len(pins):
        raise ValueError("invalid or reused receipt")
    return [(i//2 + 1, 1 + i%2, ORDER[i//2][i%2]) for i in range(k, 2*len(ORDER))]


def complete(rows, prefix, stop):
    """Reapply the original twelve-arm analysis or refuse the entire input."""
    remaining(prefix, stop)
    if type(rows) is not list or [r["manifest_sha256"] for r in rows[:len(prefix)]] != prefix:
        raise ValueError("prior results dropped, replaced or rearranged")
    if any(r["manifest_sha256"] in (stop["failed_manifest"], stop["recovery_manifest"])
           for r in rows):
        raise ValueError("interruption reused as a measurement")
    return replay(rows)
