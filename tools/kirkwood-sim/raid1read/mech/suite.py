# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed comparisons. No timings or inputs from guest boots."""

from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from .model import Case, M, run

PLAN = "b0a44eb085c5525fd2e14a6c7809e188862d0c9c7985b114b6961fbb03068b94"
CHECK = "7720554e51e02988d8986517765dc6fc268d6eeb47850e40892fe892eea779b6"
BANDS = (128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768)
SINGLE = Case(policy="single")
BASE = Case()
CASES = {
    "mixed": {"rates": (80, 40)},
    "fast": {"rates": (124, 124)},
    "slow": {"rates": (56, 56)},
    "seek2": {"seek_ms": 1, "rotation_ms": 1},
    "seek18": {"seek_ms": 11, "rotation_ms": 7},
    "zone": {"zone_pct": 60},
    "lookthrough": {"cache": 4096},
    "depth1": {"qd": 1},
    "depth16": {"qd": 16},
    "command256": {"request": 256},
    "command512": {"request": 512},
    "demand_limit": {"demand": 512},
    "pressure": {"pressure_after": 64 * M, "pressure_to": 256},
    "low_memory": {"memory": 512},
    "offset": {"origin": 1916},
    "fragments": {"extent": 1024, "gap": 3072},
    "alias": {"extent": 4096, "gap": 4096},
    "jump": {"seek_after": 131 * M, "seek_jump": 65536},
    "read_interference": {"background": "probe"},
    "scan": {"background": "scan"},
    "mirrored_write": {"background": "write"},
    "pause": {"pause_ms": 50},
    "reader": {"reader": 30},
    "second_stall": {"outage_ms": 250},
    "bus": {"bus": 84},
    "cpu": {"cpu_us_MiB": 13000},
    "coordination": {"extra_cpu_us": 80},
    "smb": {"network": 13, "cpu_us_MiB": 38000},
    "http": {"network": 98, "reader": 125},
    "warm": {"warm": True},
    "three": {"rates": (80, 80, 80)},
    "four": {"rates": (80, 80, 80, 80)},
    "ge1_dual_client_bound": {"reader": 206, "network": 220, "rates": (80, 80, 80, 80)},
    "interruption": {"stop": 13 * M},
    "disabled": {"blocked": True},
    "stream": {"size": 5120 * M},
}
CONTROL = (
    ((72, 72), 4, 3),
    ((94, 61), 8, 5),
    ((110, 82), 10, 6),
)


def compare(ref, alt):
    speed = alt["MiB_s"] / ref["MiB_s"]
    cpu = alt["cpu_us_MiB"] / ref["cpu_us_MiB"]
    p95 = alt["gaps_us"][1] / ref["gaps_us"][1]
    penalties = []
    if speed < 1.10:
        penalties.append("gain")
    if cpu > 1.10:
        penalties.append("cpu")
    if p95 > 1.25:
        penalties.append("pause")
    if alt["first_us"] > ref["first_us"] + 20000:
        penalties.append("first")
    if ref["rival_n"] and alt["rival_p95_ns"] > ref["rival_p95_ns"] * 1.25:
        penalties.append("rival")
    return {
        "gain_pct": round((speed - 1) * 100, 3),
        "cpu_pct": round((cpu - 1) * 100, 3),
        "p95_pct": round((p95 - 1) * 100, 3),
        "miss": penalties,
    }


def suite():
    if sha256(Path(__file__).with_name("PLAN.md").read_bytes()).hexdigest() != PLAN:
        raise ValueError("plan changed")
    rows = {}
    seen = {}

    def add(key, c):
        if c in seen:
            return seen[c]
        if key in rows:
            raise ValueError(key)
        out = run(c)
        params = {k: v for k, v in asdict(c).items() if v != getattr(BASE, k)}
        rows[key] = {"options": params, "result": out}
        seen[c] = key
        return key

    def native(name, c):
        names = [
            add(name + str(w), replace(c, policy="single", window=w)) for w in BANDS[:4]
        ]
        return max(names, key=lambda k: rows[k]["result"]["MiB_s"])

    ref = native("one-", BASE)
    add("one-1024-256", replace(SINGLE, window=M, request=256))
    add("one-1024-512", replace(SINGLE, window=M, request=512))
    add("one-8192", SINGLE)
    for window in BANDS:
        for region in BANDS:
            add(
                f"region-{window}-{region}", replace(BASE, window=window, region=region)
            )
    for policy in ("queue", "zload", "weighted", "target"):
        add(policy, replace(BASE, policy=policy))
    for policy in ("region", "zload", "single"):
        add(policy + "-grow", replace(BASE, policy=policy, grow=True))
    for r in (128, 512, 1024):
        add(f"cache-{r}", replace(BASE, cache=M, region=r))
    contrasts = {}

    def match(name, c, controls=False):
        if controls:
            best = native(name + "-native-", c)
        else:
            best = add(name + "-native", replace(c, policy="single", window=M))
        same = add(name + "-same", replace(c, policy="single"))
        test = add(name + "-coop", c)
        pair = {"ref": best, "same": same, "coop": test}
        for label in ("ref", "same"):
            pair["vs_" + label] = compare(
                rows[pair[label]]["result"], rows[test]["result"]
            )
        if len(set(c.rates)) > 1:
            pair["weighted"] = add(name + "-weighted", replace(c, policy="weighted"))
        if c.extent:
            pair["file"] = add(name + "-file", replace(c, policy="logical"))
        if c.background or name in ("reader", "fast", "smb"):
            pair["target"] = add(name + "-target", replace(c, policy="target"))
        contrasts[name] = pair

    match("base", BASE, True)
    for key, options in CASES.items():
        match(key, replace(BASE, **options))
    for j, (rates, seek, rotation) in enumerate(CONTROL):
        match(
            f"control-{j}",
            replace(
                BASE,
                size=320 * M,
                rates=rates,
                seek_ms=seek,
                rotation_ms=rotation,
                reader=106,
            ),
            True,
        )
    if sha256(Path(__file__).with_name("CHECK.md").read_bytes()).hexdigest() != CHECK:
        raise ValueError("check changed")
    post = []
    for label, options in (
        ("priority-probe", {"background": "probe", "priority": True}),
        ("priority-write", {"background": "write", "priority": True}),
        ("priority-scan", {"background": "scan", "priority": True}),
        ("abandon-4", {"stop": 13 * M, "window": 4 * M}),
        ("abandon-16", {"stop": 13 * M, "window": 16 * M}),
        ("dma-after", {"dma_after": True}),
        ("publish-128", {"publication": 128, "publication_us": 250}),
        ("publish-256", {"publication": 256, "publication_us": 250}),
        ("publish-1024", {"publication": 1024, "publication_us": 250}),
    ):
        post.append(label)
        match(label, replace(BASE, **options))
    keys = sorted(rows[ref]["result"])
    trace = []
    run(replace(BASE, size=16 * M, stop=5 * M), trace)
    return {
        "schema": "raid1-read-mech-v1",
        "plan": PLAN,
        "check": CHECK,
        "posthoc": post,
        "fit_allowed": False,
        "clock": "synthetic ns",
        "defaults": asdict(BASE),
        "units": "KiB for sizes, MiB/s for rates, 512B sectors, ns unless suffixed",
        "columns": keys,
        "rows": {
            k: [d["options"], [d["result"][x] for x in keys]] for k, d in rows.items()
        },
        "contrasts": contrasts,
        "example": {
            "size": 16 * M,
            "stop": 5 * M,
            "columns": list(asdict(trace[0])),
            "samples": [
                list(asdict(t).values())
                for t in trace
                if t.offset % M == 0 or t.offset % M == 896
            ],
        },
    }
