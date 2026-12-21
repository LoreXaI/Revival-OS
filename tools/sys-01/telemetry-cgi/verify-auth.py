#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the public QK ARM926 native-session extract without raw traces or a guest."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def unique(rows):
    check(len(rows) == len(dict(rows)), "duplicate key")
    return dict(rows)


def verify(path):
    raw = Path(path).read_bytes()
    check(digest(raw) == "ccc9fa13a7f10fc2e02d6f47058a9d0f2c7b1aa17bbdd6ba0c5f4cf2dc1087d5", "extract")
    data = json.loads(raw, object_pairs_hook=unique)
    check(data["schema"] == "sys01-telemetry-auth-v1", "format")
    check(data["timing_eligible"] is data["fit_allowed"] is False, "scope")
    check(data["p1_source_sha256"] == "f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794", "root")
    for name in ("telemetry.patch", "replay.sh", "test-telemetry.py"):
        check(digest(Path(__file__).with_name(name).read_bytes()) == data["code_hashes"][name], name)
    check(data["cases"] == dict(byte_comparisons=53, guest_https=52, host_cgi=62,
                                validated_bodies=12, wrapper=6), "scope counts")
    modes = ["stock", "candidate", "error", "mismatch", "restored"]
    check([s["stage"] for s in data["stages"]] == modes, "stages")
    paths = [
        "/usr/libexec/revival-observer/web-session.cgi",
        "/usr/libexec/revival-observer/admin-broker",
        "/usr/lib/revival/web-access-policy.sh", "/usr/lib/revival/storage-alert-cache.sh",
        "/usr/share/revival-observer/lighttpd.conf", "/usr/share/revival-observer/lighttpd-web.conf",
        "/usr/sbin/revival-observer", "/usr/sbin/revival-web-provision", "/usr/sbin/lighttpd",
        "/usr/sbin/revival-accounts", "/usr/sbin/revival-state",
    ]
    ordinary = {p: data["unchanged_sha256"][Path(p).name] for p in paths}
    statuses = Counter()
    bodies = 0
    for stage in data["stages"]:
        mode = stage["stage"]
        elf = data["telemetry_sha256"]["prototype" if mode == "candidate" else "stock"]
        if mode == "error":
            elf = digest(b"")
        wrapper = data["wrapper_sha256"]["stock" if mode in ("stock", "restored") else "prototype"]
        hashes = {"/usr/libexec/revival-telemetry": elf,
                  "/usr/libexec/revival-observer/telemetry.cgi": wrapper, **ordinary}
        manifest = "".join(f"{h}  {name}\n" for name, h in hashes.items()).encode()
        check(digest(manifest) == stage["manifest_sha256"], f"{mode} binary pair")
        expected = {"anonymous": 401, "anonymous-end": 401, "login": 200, "logout": 200,
                    "login-user": 200, "denied-user": 401, "logout-user": 200}
        labels = set()
        if mode in ("error", "mismatch"):
            expected["unavailable"] = 503
        else:
            labels = {"base", "workload", "parallel", "parallel-w"}
            expected["invalid"] = 400
            expected.update(dict.fromkeys(labels, 200))
        check(expected == stage["responses"], f"{mode} statuses")
        statuses.update(stage["responses"].values())
        result = stage["verified_body_sha256"]
        check(set(result) == labels and all(re.fullmatch("[0-9a-f]{64}", s)
                                           for s in result.values()), f"{mode} body fingerprints")
        bodies += len(result)
    check(statuses == {200: 32, 400: 3, 401: 15, 503: 2} and bodies == 12, "totals")
    print("OK 5 paired manifests, 52 HTTPS responses, 12 body digests, original pair restored")


if __name__ == "__main__":
    verify(sys.argv[1])
