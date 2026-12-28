# SPDX-License-Identifier: GPL-3.0-or-later
"""PHY-01 public replay and optional private verification. No acquisition."""

import argparse
import json
from pathlib import Path

from mem04.transfer import digest
from phy01 import freeze, scorecard, windows

from . import (
    DATA,
    HERE,
    E,
    archive,
    canonical,
    check,
    models,
    receiver,
    service,
    source,
)


def dataset():
    rows = []
    for f in ("off01", "off02"):
        d = source(f)
        windows.verify(d)
        for i, r in enumerate(d["rows"]):
            rows.append(
                {
                    "id": d["id"] + "-" + r["peer"],
                    "source": f,
                    "index": i,
                    "MiB": 32,
                    "sha256": r["raw_sha256"],
                    "nas_retrans": r["tx"]["tcp"]["total_retrans"],
                    "pc_retrans": r["rx"]["tcp"]["total_retrans"],
                    "pc_repeat_B": r["rx"]["tcp"]["bytes_retrans"],
                }
            )
    for f in ("smb", "igb"):
        for i, r in enumerate(source(f)["rows"]):
            t = r["tcp"]
            rows.append(
                {
                    "id": r.get("slot", r.get("arm")),
                    "source": f,
                    "index": i,
                    "MiB": 49,
                    "sha256": r["manifest_sha256"],
                    "nas_retrans": t["nas"]["total_retrans"],
                    "pc_retrans": t["pc"]["total_retrans"],
                    "pc_repeat_B": t["pc"]["bytes_retrans"],
                }
            )
    check(
        len({r["sha256"] for r in rows}) == len(rows) == 10,
        "duplicate or missing window",
    )
    return {
        "schema": "transfer96-index-1",
        "boot_clusters": 1,
        "fit_allowed": False,
        "original_role": "validation",
        "new_models_role": "history",
        "windows": rows,
        "veto": source("smb")["stop"],
        "totals": {
            k: sum(r[k] for r in rows)
            for k in ("MiB", "nas_retrans", "pc_retrans", "pc_repeat_B")
        },
    }


def report(a):
    check(a["fit_allowed"] is False and a["schema"] == "transfer96-history-1", "scope")
    check(
        canonical(freeze.predictions()) == source("prior")
        and canonical(scorecard.summary()) == source("scorecard"),
        "prior",
    )
    return canonical(
        {
            "fit_allowed": False,
            "profile_changed": False,
            "layout": models.layout(),
            "irq": models.irq(a),
            "smb": service.compare(a),
            "receiver": receiver.compare(a),
            "ack_sensitivity": receiver.sensitivity(),
            "smb_sensitivity": service.sensitivity(),
        }
    )


def read(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def verify(root=None):
    m = read("manifest")
    for base, key in (
        (E, "sources"),
        (HERE, "modules"),
        (HERE.parent, "dependencies"),
        (DATA, "attachments"),
    ):
        for name, h in m[key].items():
            check(digest(base / name) == h, name)
    check(
        "".join(f"{digest(p)}  {p.name}\n" for p in sorted(DATA.glob("*.json")))
        == (DATA / "SHA256SUMS.txt").read_text(),
        "inventory",
    )
    check(dataset() == read("index"), "index")
    a = read("extract")
    if root is not None:
        check(archive.extract(root) == a, "private extraction")
    check(report(a) == read("report"), "report")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    verify(args.archive)
    print("Transfer96 PASS", "archive" if args.archive else "public")
