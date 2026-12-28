# SPDX-License-Identifier: GPL-3.0-or-later
"""Historical gauges at sampled instants. File projections can overlap."""

import json
from collections import Counter
from hashlib import sha256

from sim07b.retrans import PUBLIC

from .bridge import check

PIN = "48c62d3c948e3516e7e26470ac208ab76fe590f6d60b4fec01df9cf4733db5e6"
KEYS = (
    "snd_cwnd",
    "snd_wnd",
    "snd_ssthresh",
    "unacked",
    "notsent_bytes",
    "delivery_rate",
    "pacing_rate",
    "snd_mss",
)
ROOTS = ("eth-06", "mem-03", "mem03-close", "sim-07", "sim-07b", "sys-01")


def samples(obj):
    if isinstance(obj, dict):
        if "snd_cwnd" in obj:
            n = obj["snd_cwnd"]
            for i in range(len(n) if isinstance(n, list) else 1):
                row = [obj.get(key) for key in KEYS]
                if isinstance(n, list):
                    check(
                        all(x is None or len(x) == len(n) for x in row), "paired keys"
                    )
                    row = [None if x is None else x[i] for x in row]
                check(all(x is None or type(x) is int for x in row), "gauge")
                yield tuple(row)
        for v in obj.values():
            yield from samples(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from samples(v)


def extract(archive, pins=None):
    check(PIN.encode() in (PUBLIC / "witness.json").read_bytes(), "witness")
    sources = {}
    b2 = []
    for group in ROOTS:
        root = archive / group
        for p in sorted(root.rglob("*.json")):
            if p.is_symlink() or p.stat().st_size > 100 * 1024**2:
                continue
            raw = p.read_bytes()
            if b'"snd_cwnd"' not in raw:
                continue
            pin = sha256(raw).hexdigest()
            if pins is not None and (pin not in pins or pins[pin][0] != group):
                continue
            obj = json.loads(raw)
            rows = Counter(samples(obj))
            if not rows:
                continue
            if pin == PIN:
                b2 = [
                    [k, x[k]["marker"], *[x[k]["tcp"].get(key) for key in KEYS]]
                    for x in obj["rows"]
                    for k in ("nas", "pc")
                ]
            if pin in sources:
                continue
            family = (
                p.stem
                if p.stem
                in (
                    "pair",
                    "endpoint-pair",
                    "pc",
                    "ge0",
                    "aa",
                    "coexist",
                    "pilot-result",
                    "perf-result",
                    "tcp-app-v2",
                )
                else "other"
            )
            sources[pin] = [group, family, [[*r, k] for r, k in rows.items()]]
    check(len(b2) == 4, "B2 clocks")
    return {"fields": [*KEYS, "multiplicity"], "sources": sources, "b2": b2}


def report(data):
    check(
        data["fields"] == [*KEYS, "multiplicity"] and PIN in data["sources"], "schema"
    )
    families = {}
    values = Counter()
    for group, kind, rows in data["sources"].values():
        key = group + "/" + kind
        entry = families.setdefault(
            key, {"files": 0, "fields": Counter(), "hist": Counter(), "selected": []}
        )
        entry["files"] += 1
        for row in rows:
            *fields, count = row
            check(len(fields) == len(KEYS) and count > 0, "field count")
            for k, v in zip(KEYS, fields, strict=True):
                if v is not None:
                    entry["fields"][k] += count
            n = fields[0]
            values[n] += count
            entry["hist"][n] += count
            if n in (30, 31, 32, 33, 45, 46, 47, 48, 49):
                entry["selected"].append(row)
    for entry in families.values():
        entry["selected"].sort(key=str)
    return {
        "files": len(data["sources"]),
        "observations": values.total(),
        "hist": values,
        "families": families,
        "b2": data["b2"],
    }
