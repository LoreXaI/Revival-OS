#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check published QK-01 summaries and bindings without starting a guest."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "wiki/docs/testing/evidence/sys-01/telemetry-v1"


def check(ok, where):
    if not ok:
        raise ValueError(where)


def load(name):
    return json.loads((DATA / name).read_bytes())


def verify():
    manifest = load("manifest.json")
    for folder, section, names in [
        (DATA, "attachments", {"direct.json", "https.json"}),
        (HERE, "sources", {"telemetry.patch", "replay.sh", "test-telemetry.py"}),
    ]:
        check(set(manifest[section]) == names, section)
        for name, digest in manifest[section].items():
            check(sha256((folder / name).read_bytes()).hexdigest() == digest, name)

    direct, https = load("direct.json"), load("https.json")
    check(direct["p1_sha256"] == https["p1_sha256"], "p1")
    check(direct["fit_allowed"] is https["fit_allowed"] is False, "fit")
    check(direct["per_case"] == 12, "replicates")
    final = https["comparison"]["final"]
    check(direct["candidate_sha256"] == final["collector_sha256"], "collector")
    check(direct["wrapper_sha256"] == final["cgi_sha256"], "wrapper")
    expected = {"base": (1, 1), "empty": (11, 4), "emptyw": (12, 4),
                "cache": (26, 19), "cachew": (30, 22), "alertw": (30, 22)}
    for arm, variant in (("stock", "stock"), ("candidate", "final")):
        row = direct["arms"][arm]
        check(row["valid_json_n"] == 72 and row["all_descendants_exit_zero"], arm)
        for name, counts in expected.items():
            r = row["summary"][name]
            tasks, execs = counts if arm == "stock" or name == "base" else (3, 2)
            check(r["tasks"] == [tasks]*3 and r["execs"] == [execs]*3, name)
            check(r["status"] == [0]*3, name)
        for name, opens in (("T2", 1), ("T3", 5), ("T4", 1), ("T5", 5)):
            g = https["comparison"][variant]["arms"][name]
            b = g["burst"]
            check(g["get_200"] == 5 and g["tcp_reuses"] == 5 - opens, name)
            check(b["opens"] == b["tls13"] == opens and b["resumed"] == 0, name)
            check(b["ticks_sum"] == sum(b[k] for k in ("u", "s", "cu", "cs")), name)
            per_call = row["summary"]["alertw"]["tasks"][1] if name in ("T4", "T5") else 0
            check(b["tasks"] == 5 * per_call, name)
            print(variant, name, b["opens"], b["tasks"], b["ticks_sum"])
    print("OK 144 direct calls, 40 HTTPS requests")


if __name__ == "__main__":
    verify()
