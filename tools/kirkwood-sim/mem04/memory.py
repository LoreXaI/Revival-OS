# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04. Read existing captures only. No machine queries, no live defaults."""

import hashlib
import itertools
import json
import re
from pathlib import Path
from statistics import median

EVIDENCE = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/eth06"
H3 = "1898d6741ad3be5a6d1d08d7750cec2e9ea6f0c15a7a70fe94de29a90bcb86dd"
CONFIG = "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06"
FIELDS = [
    "MemTotal",
    "MemFree",
    "MemAvailable",
    "Buffers",
    "Cached",
    "SwapCached",
    "Active(file)",
    "Inactive(file)",
    "Shmem",
    "Slab",
    "SReclaimable",
    "SUnreclaim",
    "KReclaimable",
    "KernelStack",
    "PageTables",
    "Dirty",
    "Writeback",
    "SwapTotal",
    "SwapFree",
]
MARKERS = ("baseline", "active", "after-get", "idle")


def check(ok, where):
    if not ok:
        raise ValueError(where)


def pick(d, *keys):
    return {k: d[k] for k in keys}


def meminfo(text):
    """Linux prints kB in units of 1024 B. Leave absent fields absent."""
    result = {}
    for k, n in re.findall(r"^([^:\s]+):[ \t]+(\d+)[ \t]+kB$", text, re.MULTILINE):
        if k in FIELDS:
            check(k not in result, k)
            result[k] = int(n)
    check(
        0 <= result["MemFree"] <= result["MemTotal"]
        and 0 <= result["MemAvailable"] <= result["MemTotal"],
        "meminfo",
    )
    return result


def ring(rx=128, tx=512):
    """Logical driver requests, MTU 1500, one queue per direction."""
    reserve = 100 * 2 + 17
    check(0 < rx <= 4096 and reserve * 2 <= tx <= 4096, "queue sizes")
    amounts = {
        "rx_descriptors": 16 * rx,
        "rx_pointers": 4 * rx,
        "rx_initial_charge": 2016 * rx,
        "tx_descriptors": 16 * tx,
        "tx_mapping": tx,
        "tx_tso_headers": 256 * tx,
    }
    return {
        "rx": rx,
        "tx": tx,
        "stop": tx - reserve,
        "wake": (tx - reserve) // 2,
        "components_B": amounts,
        "logical_B": sum(amounts.values()),
        "rx_overlap_dma_B": 1536 * rx,
    }


def worker(rows):
    a, b = [r["nas"] for r in rows]
    check((a["marker"], b["marker"]) == ("first", "last"), "worker endpoints")
    x, y = a["worker"], b["worker"]
    check(
        x["pid"] == y["pid"]
        and x["start"] == y["start"]
        and y["hwm_kib"] >= x["hwm_kib"],
        "worker identity",
    )
    return {
        "hwm_KiB": [x["hwm_kib"], y["hwm_kib"]],
        "rss_KiB": [x["rss_kib"], y["rss_kib"]],
        "retrans": b["tcp"]["total_retrans"] - a["tcp"]["total_retrans"],
    }


def extract(archive):
    """One deterministic projection from a private lab-results root and public receipts."""
    hashes = {}

    def read(path, pin=None):
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if pin:
            check(pin == digest, path.name)
        label = (
            "public/" + str(path.relative_to(EVIDENCE))
            if path.is_relative_to(EVIDENCE)
            else str(path.relative_to(archive))
        )
        hashes[label] = digest
        return raw.decode()

    def load(path):
        return json.loads(read(path))

    def public(name):
        return load(EVIDENCE / (name + ".json"))

    def flights(folder):
        result = []
        for edge in ("pre", "post"):
            text = read(folder / (edge + "flight.raw"))
            (n,) = re.findall(r"^flight-capacity (\d+) ", text, re.MULTILINE)
            result.append(int(n))
        return result

    b = archive / "eth-06/b"
    read(archive / "eth-06/a/kernel/H3.c", H3)
    read(archive / "eth-06/a/napi96/ref/obj/.config", CONFIG)
    h3 = load(archive / "qk-ram-01/b/passive-h3-01.json")
    data = {
        "schema": "mem04-memory-v1",
        "sha256": hashes,
        "passive_H3_KiB": meminfo("\n".join(h3["mem"])),
    }
    bus = archive / "qk-ram-01/b"
    read(bus / "bus_matrix.sh")
    data["BUS01"] = []
    for group in ("nic-02", "disk-01"):
        path = bus / ("bus-matrix-" + group)
        audit = load(path / "report.json")
        check(audit["status"] == "verified" and audit["cleanup_verified"], "BUS01")
        raw = read(path / "raw.txt").split("sample ")[1:]
        windows = list(map(json.loads, read(path / "summary.jsonl").splitlines()))
        check(len(raw) == 2 * len(windows) == 24, group)
        for i, x in enumerate(windows):
            pair = raw[2 * i : 2 * i + 2]
            for j, side in enumerate(("before", "after")):
                check(pair[j].startswith(side + " "), side)
                for k, v in x["mem_" + side + "_KiB"].items():
                    check(f"{k}: {v}" in pair[j].splitlines(), k)
            for k, v in x["vm"].items():
                a, c = [
                    int(re.search(r"^" + k + r" (\d+)$", t, re.MULTILINE)[1])
                    for t in pair
                ]
                check(c - a == v, k)
            data["BUS01"].append(
                dict(
                    **pick(x, "id", "mem_before_KiB", "mem_after_KiB", "vm"),
                    duration_ns=x["after_ns"] - x["before_ns"],
                )
            )
    series = {}
    for name, prefix, stem in (
        ("MEM03-close", "mem03-close/b/sessions/m03c-solo-aa-01", "m03c-solo-aa"),
        (
            "SYS01-e08",
            "sys-01/b/operational-v1/resume-07/sessions",
            "sys01-e08-standby-app-v2-off-aa",
        ),
    ):
        sessions = []
        for pair in range(1, 7):
            for side in (1, 2):
                path = archive / prefix / f"{stem}-{pair:02}-{side}"
                g = list(map(json.loads, read(path / "group.jsonl").splitlines()))
                markers = list(MARKERS)
                if name == "SYS01-e08":
                    markers.insert(0, "cold")
                check([x["marker"] for x in g] == markers, "markers")
                check(
                    all(x["end_ns"] <= y["begin_ns"] for x, y in itertools.pairwise(g)),
                    "intervals",
                )
                samples = {}
                for x in g:
                    m = x["marker"]
                    check(
                        x["trees"]
                        == x["established"]
                        == int(m in ("active", "after-get")),
                        m,
                    )
                    samples[m] = {
                        "available_KiB": x["memavailable_kib"],
                        "group_rss_KiB": x["rss_kib"],
                        "established": x["established"],
                        "start_ns": x["begin_ns"] - g[0]["begin_ns"],
                        "span_ns": x["end_ns"] - x["begin_ns"],
                    }
                sessions.append(
                    dict(
                        pair=pair,
                        side=side,
                        samples=samples,
                        **worker(load(path / "endpoint-pair.json")["rows"]),
                    )
                )
        series[name] = sessions
    data["series"] = series
    p4 = {}
    for folder, ids in [
        ("app", ["d-a8"]),
        ("app-r3", ["d-b1-r3", "d-b2", "d-a2"]),
        (
            "app-combinations-r2",
            [
                f"extra-{k}-r2"
                for k in (
                    "d-default-1",
                    "d-default-8",
                    "first128-8",
                    "iov120-1",
                    "iov132-1",
                )
            ],
        ),
        (
            "peer-diagnostic",
            ["p4-igb-01-" + k for k in ("off-before", "on", "off-after")],
        ),
    ]:
        for case in ids:
            path = b / ("f6-p4-" + folder) / ("eth06-f6-92-" + case)
            before, after = [
                load(path / (s + "-edge.json"))["flight"] for s in ("before", "after")
            ]
            check(before["boot"] == after["boot"], "boot")
            p4[case] = dict(
                available_KiB=[before["mem_kib"], after["mem_kib"]],
                **worker(load(path / "endpoint-pair.json")["rows"]),
            )
    data["H3_P4"] = p4

    val = []
    for x in public("t0-85-v1/observed")["windows"]:
        if x["status"] != "complete":
            continue
        a = x["alias"]
        path = b / "vendor85" / a / (a + "-" + x["phase"] + "-" + x["case"])
        val.append(
            dict(**pick(x, "index", "case", "phase"), available_KiB=flights(path))
        )
        if x["index"] == 2:
            data["peak85_TX_single"] = x["bank"]["totals"]["peak"]
    data["T0_85"] = val
    data["peak94_GE0"] = {
        x["case"]: x["internal"]["peak"]
        for x in public("val-94-v1/validation")["cases"]
    }
    root = b / "f6-94-characterize"
    admitted = load(root / "closure-94.json")["admitted"]
    chars = []
    for x in public("char-94-v1/flows"):
        i = x["position"]
        adm = admitted[str(i)]
        path = root / adm["turn"] / f"{i:02}"
        read(path / "generation.json", adm["generation_sha256"])
        chars.append(
            dict(
                **pick(x, "position", "mode", "role", "phase"),
                ports=sorted({f["port"] for f in x["flows"]}),
                available_KiB=flights(path),
            )
        )
    check(len(chars) == len(admitted) == 48, "94 coverage")
    data["R4_94"] = chars
    cache = public("cache-91-v1/memory")
    data["private91"] = {k: cache[k] for k in ("control", "trial")}
    qemu = []
    for nic in ("rtl", "virtio"):
        for i in range(1, 5):
            x = load(
                b / "f6-peer93-pc-r2" / (nic + "-output-02") / f"{i:02}-edges.json"
            )
            qemu.append(
                dict(
                    nic=nic,
                    **pick(x, "cap_MiB", "qd1"),
                    mem_KiB=[meminfo(x[s]["meminfo"]) for s in ("pre", "post")],
                )
            )
    data["guest93"] = qemu

    obs = public("v1/observer")
    dashboard = [
        dict(
            on=row["dashboard_on"],
            latencies_ns=row["dashboard_ns"],
            **pick(v, "busy_ns", "worker_ns", "elapsed_ns", "gap45_ns"),
        )
        for row, v in zip(obs["rows"], obs["effect"]["measurements"], strict=True)
    ]
    qk = public("resume-v2/selection")
    data["observers"] = {
        "H3_idle": pick(
            public("idle-h3-v1/measurement"),
            "cpu_pct",
            "interval_ns",
            "task_creations",
            "wake_delta",
            "power_checks_per_disk",
            "smart_acquisition_delta",
            "nfs_mounted",
            "pure_idle_eligible",
        ),
        "dashboard": dashboard,
        "guest_cycle": qk["variants"]["web"]["task_creations_per_cycle"]["lan_tls"],
        "guest_s": qk["qk_window_s"],
        "guest_avoided": [q["avoided_on_common_counts"] for q in qk["qk"]],
        "idle96": pick(
            load(b / "deploy-96/idle-dashboard-96/summary.json"),
            "candidate",
            "cpu_percent",
            "observed_seconds",
            "foreground_tabs",
            "expected_poll_seconds",
            "period_seconds",
        ),
    }
    return data


def span(numbers):
    values = list(numbers)
    return [min(values), median(values), max(values)]


def session_stats(sessions):
    changes = {}
    for m in MARKERS:
        values = [x["samples"][m]["available_KiB"] for x in sessions]
        diff = [
            v - x["samples"]["baseline"]["available_KiB"]
            for x, v in zip(sessions, values)
        ]
        changes[m] = {
            "available_KiB": span(values),
            "delta_KiB": span(diff),
            "below_baseline": sum(v < 0 for v in diff),
        }
    return {
        "n": len(sessions),
        "markers": changes,
        "group_rss_baseline_KiB": span(
            x["samples"]["baseline"]["group_rss_KiB"] for x in sessions
        ),
        "hwm_last_KiB": span(x["hwm_KiB"][1] for x in sessions),
        "hwm_delta_KiB": span(b - a for a, b in (x["hwm_KiB"] for x in sessions)),
    }


def paired_dash(rows):
    check(len(rows) == 8, "dashboard coverage")
    differences = []
    for i in range(0, 8, 2):
        off, on = sorted(rows[i : i + 2], key=lambda x: x["on"])
        check(
            not off["on"]
            and on["on"]
            and not off["latencies_ns"]
            and on["latencies_ns"],
            "pair",
        )
        differences.append(
            {
                k: on[k] - off[k]
                for k in ("busy_ns", "elapsed_ns", "worker_ns", "gap45_ns")
            }
        )
    return {
        "on_minus_off": differences,
        "max_response_ns": max(t for x in rows for t in x["latencies_ns"]),
    }


def summary(rows):
    return {
        "n": len(rows),
        "available_KiB": span(v for x in rows for v in x["available_KiB"]),
        "delta_KiB": span(b - a for a, b in (x["available_KiB"] for x in rows)),
    }


def report(data):
    """Portable reduction. All three-number ranges are min, median, max."""
    check(data["schema"] == "mem04-memory-v1", "schema")
    check({x["index"] for x in data["T0_85"]} == set(range(1, 18)) - {4, 8, 15}, "85")
    check(
        {x["position"] for x in data["R4_94"]} == set(range(1, 53)) - {7, 28, 49, 50},
        "94",
    )
    check(len(data["T0_85"]) == 14 and len(data["R4_94"]) == 48, "admitted counts")
    check(all(len(rows) == 12 for rows in data["series"].values()), "session counts")
    pressure = {}
    for label, group, count in [("rx", "rx", 3), ("tx", "tx", 9), ("disk", "sata", 12)]:
        rows = [x for x in data["BUS01"] if x["id"].split("-")[0] == group]
        check(len(rows) == len({x["id"] for x in rows}) == count, group)
        pressure[label] = {
            "n": len(rows),
            "delta_available_KiB": span(
                x["mem_after_KiB"]["MemAvailable"] - x["mem_before_KiB"]["MemAvailable"]
                for x in rows
            ),
            "scans": sum(
                bool(x["vm"]["pgscan_direct"] or x["vm"]["pgscan_kswapd"]) for x in rows
            ),
            "totals": {
                k: sum(x["vm"][k] for x in rows)
                for k in (
                    "pgscan_direct",
                    "pgscan_kswapd",
                    "pgmajfault",
                    "nr_written",
                    "nr_dirtied",
                )
            },
        }
    p4 = {
        k: {
            "delta_hwm_KiB": x["hwm_KiB"][1] - x["hwm_KiB"][0],
            "delta_available_KiB": x["available_KiB"][1] - x["available_KiB"][0],
            "retrans": x["retrans"],
        }
        for k, x in data["H3_P4"].items()
    }
    obs = data["observers"]
    controls = data["private91"]
    return {
        "sources": len(data["sha256"]),
        "range_order": ["min", "median", "max"],
        "passive_H3_KiB": data["passive_H3_KiB"],
        "BUS01": pressure,
        "series": {k: session_stats(x) for k, x in data["series"].items()},
        "H3_P4": p4,
        "T0_85": summary(data["T0_85"]),
        "R4_94": {
            str(n): summary([x for x in data["R4_94"] if len(x["ports"]) == n])
            for n in (1, 2)
        },
        "rings": [ring(128, 434), ring(), ring(256, 1024)],
        "peak94_GE0": data["peak94_GE0"],
        "peak85_TX_single": data["peak85_TX_single"],
        "extra_private91_B": controls["trial"]["request_B"]
        - controls["control"]["request_B"],
        "socket_sensitivity_KiB": [
            {"connections": n, "per_connection": s, "additional": n * s}
            for n in (1, 4, 16)
            for s in (64, 256, 1024)
        ],
        "observers": dict(
            **pick(obs, "H3_idle", "idle96", "guest_cycle", "guest_s"),
            dashboard=paired_dash(obs["dashboard"]),
            guest_avoided={
                k: sum(x[k] for x in obs["guest_avoided"]) for k in ("web", "fan")
            },
        ),
        "guest93": {
            k: span(s[k] for x in data["guest93"] for s in x["mem_KiB"]) for k in FIELDS
        },
        "fit_allowed": False,
        "guaranteed_margin_KiB": None,
    }
