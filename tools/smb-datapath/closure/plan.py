#!/usr/bin/env python3
"""Frozen order and decision thresholds for the final SMB bench."""

import json


BASE = "f5d0fb125865539cc2de4867d8305f29dbcf39e2"
MIB = 2**20
SECONDS = 60
CONFIGURATIONS = {
    "O": (8192, "afalg", "stock"),
    "S": (8192, "software", "stream32"),
    "W": (120, "software", "stock"),
    "C": (120, "afalg", "stock"),
    "F": (8192, "software", "stock"),
    "T": (128, "afalg", "stock"),
    "D": (256, "afalg", "stock"),
}
OFFERS = {"solo": None, "limit": 8, "free": 0}
MARGINS = {
    "smb_bytes_per_window": 8*MIB,
    "nfs_bytes_per_window": 6*MIB,
    "dashboard_p95_ns": 400_000_000,
    "file_pause_ns": 1_000_000_000,
    "peak_rss_kib": 4096,
}
FIXED = {
    "closure-fixed-48": ((2, 22, 42), 16, ("SC", "CS")),
    "closure-fixed-49": ((2,), 49, ("CS",)),
}


def block(offer, session, trials):
    def row(arm, pair, stage, comparison, observed):
        kib, provider, tx = CONFIGURATIONS[arm]
        return dict(arm=arm, cap=kib*1024, provider=provider, tx=tx, offer=offer,
                    pair=pair, block=session, stage=stage, comparison=comparison,
                    observed=observed, seconds=SECONDS)

    rows = [row("O", None, "opening", None, False)]
    for pair, (order, comparison, observed) in enumerate(trials, 1):
        rows.extend(row(arm, pair, "copies", comparison, observed) for arm in order)
    rows.append(row("O", None, "closing", None, False))
    return rows


def plans():
    result = {
        "closure-os-1": block(8, 1, [("OS", "S-O", False), ("SO", "S-O", False)]),
        "closure-os-2": block(8, 2, [("SO", "S-O", False), ("OS", "S-O", False)]),
        "closure-cs-free-confirm": block(0, 3, [("CS", "C-S", False), ("SC", "C-S", False)]),
        "closure-observed": block(8, 1, [("SO", "S-O", True), ("CS", "C-S", True)]),
        "closure-controls": block(8, 1, [("WC", "C-W", False), ("FW", "W-F", False),
                                        ("CO", "C-O", False), ("OC", "C-O", False),
                                        ("WD", "D-W", True)]),
    }
    for index, (load, offer) in enumerate(OFFERS.items()):
        result[f"closure-screen-{load}"] = block(offer, 1, [("OS" if index != 2 else "SO", "S-O", False)])
        for session in (1, 2):
            orders = ("CS", "SC") if (index+session)%2 else ("SC", "CS")
            result[f"closure-cs-{load}-{session}"] = block(offer, session, [(order, "C-S", False) for order in orders])
    return result


def fixed_plans():
    result = {}
    for name, (offsets, size, orders) in FIXED.items():
        rows = []
        for pair, order in enumerate(orders, 1):
            for arm in order:
                kib, provider, tx = CONFIGURATIONS[arm]
                rows.append(dict(arm=arm, cap=kib*1024, provider=provider, tx=tx, offer=8,
                                 pair=pair, block=1, stage="fixed", comparison="C-S", observed=True,
                                 get_offsets_s=list(offsets), get_bytes=size*MIB,
                                 planned_bytes=len(offsets)*size*MIB, seconds=SECONDS))
        result[name] = rows
    return result


if __name__ == "__main__":
    print(json.dumps({"base": BASE, "margins": MARGINS, "blocks": plans(), "fixed": fixed_plans()}, indent=2))
