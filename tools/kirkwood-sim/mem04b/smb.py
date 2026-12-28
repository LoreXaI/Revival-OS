# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay of paired SMB reads and concurrent guest SHA-256 maintenance."""

import json
from pathlib import Path
from statistics import median
from unittest.mock import patch

from mem04 import plain
from sim07c.half import check, digest

from . import smb_guest as guest
from . import smb_mirror

SCHEMA = "mem04b-smb-v1"
PUBLIC = guest.HERE.parents[2] / "wiki/docs/testing/evidence/mem04b/v1/smb.json"
NETTLE = "1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8"
ORDER = plain.ORDER
# cp_rx_skb accounts skb->len only after eth_type_trans consumed ETH_HLEN.
REQUEST_RX = 223 - 14
ACK_RX = 60 - 14
REPEAT = PUBLIC.with_name("smb2.json")


def extract(work):
    """Keep the original PLAIN checks and link each connection to its own CPU work."""
    check(digest(work / "competition.md") == guest.PLAN, "plan")
    extra = []
    for i in range(len(ORDER)):
        p = work / f"sm{i:02}/competition.json"
        extra.append({"source": digest(p), "samples": json.loads(p.read_bytes())})
    data = {
        "schema": SCHEMA,
        "smb": plain.extract(work),
        "competition": extra,
        "binary": digest(work / "hash"),
        "plan": guest.PLAN,
    }
    if (work / "repeat.md").is_file():
        data["replication"] = {
            "plan": digest(work / "repeat.md"),
            "runner": digest(Path(smb_mirror.__file__)),
        }
    report(data)
    return data


def measure(sample):
    """Use completed prefixes at exact targets. The NIC counters follow slightly later."""
    check(sample["digest"] == guest.HASH, "maintenance digest")
    start, rx0, tx0 = sample["base"]
    check(start > 0 and min(rx0, tx0) >= 0, "monotonic base")
    points = {}
    blocks0 = stamp0 = cpu0 = 0
    rx_last, tx_last = rx0, tx0
    for target, edge in zip(range(150, 1000, 100), sample["edges"]):
        ms, blocks, before, after, rx, tx, cpu, observed = edge
        check(
            ms == target
            and blocks0 <= blocks < 2048
            and cpu0 <= cpu <= sample["cpu_ns"]
            and 0 <= before <= 1000000 * ms < after <= observed
            and stamp0 <= observed <= sample["elapsed_ns"]
            and rx_last <= rx
            and tx_last <= tx,
            "maintenance chronology",
        )
        points[ms] = {
            "blocks": blocks,
            "rx_B": rx - rx0,
            "tx_B": tx - tx0,
            "cpu_ms": cpu / 1e6,
            "before_ms": ms - before / 1e6,
            "crossing_ms": after / 1e6 - ms,
            "observed_ms": observed / 1e6 - ms,
        }
        blocks0, stamp0, cpu0 = blocks, observed, cpu
        rx_last, tx_last = rx, tx
    check(
        len(points) == len(sample["edges"])
        and 550 in points
        and (950 in points or sample["elapsed_ns"] < (max(points) + 100) * 1000000)
        and sample["cpu_ns"] > 0,
        "complete maintenance window",
    )
    a, b = points[150], points[550]
    tx = b["tx_B"] - a["tx_B"]
    common = b["blocks"] - a["blocks"]
    requests = [
        n
        for n in range(1, 8)
        if a["rx_B"] >= n * REQUEST_RX and (a["rx_B"] - n * REQUEST_RX) % ACK_RX == 0
    ]
    return {
        "requests_seen": requests,
        "blocks": common,
        "hash_MiB": common / 64,
        "tx_B": tx,
        "hash_elapsed_ms": sample["elapsed_ns"] / 1e6,
        "hash_cpu_ms": sample["cpu_ns"] / 1e6,
        "first_rx_B": a["rx_B"],
        "last_tx_B": b["tx_B"],
        "late_ms": max(a["observed_ms"], b["observed_ms"]),
        "overlap": len(requests) == 1 and tx >= plain.MIB and b["tx_B"] < 6 * plain.MIB,
        "windows": [
            points[t]["blocks"] - points[t - 400]["blocks"] for t in points if t >= 550
        ],
        "edge_cpu_ms": b["cpu_ms"] - a["cpu_ms"],
    }


def report(data):
    check(
        data["schema"] == SCHEMA
        and data["plan"] == guest.PLAN == digest(guest.HERE / "smb_plan.md"),
        "schema or plan",
    )
    order = ORDER
    if "replication" in data:
        check(
            data["replication"]
            == {
                "plan": digest(guest.HERE / "smb_repeat.md"),
                "runner": digest(Path(smb_mirror.__file__)),
            },
            "replication",
        )
        order = smb_mirror.ORDER
    with patch.object(plain, "ORDER", order):
        service = plain.report(data["smb"])
    rows = service["runs"]
    for row, trace, item in zip(
        rows, data["smb"]["cases"], data["competition"], strict=True
    ):
        s = item["samples"]
        check(
            s["index"] == row["index"]
            and s["affinity"] == [2, 3]
            and s["hash_source"] == digest(guest.HERE / "smb_hash.c")
            and s["runner"] == digest(Path(guest.__file__))
            and s["plain"] == digest(Path(plain.__file__))
            and s["nettle"] == NETTLE
            and s["plan"] == guest.PLAN
            and s["hash_program"] == data["binary"],
            "configuration",
        )
        obs = trace["socket"]
        check(
            all(
                obs["begin"][k] <= n <= obs["end"][k]
                for k, n in zip(("eth0_rx_B", "eth0_tx_B"), s["base"][1:], strict=True)
            ),
            "NIC brackets",
        )
        rx = obs["end"]["eth0_rx_B"] - obs["begin"]["eth0_rx_B"]
        packets = obs["end"]["eth0_rx"] - obs["begin"]["eth0_rx"]
        check(
            packets >= 7 and rx == 7 * REQUEST_RX + (packets - 7) * ACK_RX,
            "8139cp RX accounting",
        )
        row.update(measure(s))
        ticks = sum(
            obs["end"][k] - v for k, v in obs["begin"].items() if k.startswith("cpu_")
        )
        # On this guest the coarse wall-time estimate covers the launch and the seven
        # replies. The hash timer begins after the first /proc/stat snapshot.
        row.update(
            ticks_ms=10 * ticks, joint_proxy_ms=max(10 * ticks, row["hash_elapsed_ms"])
        )
        row["valid"] = row["clean"] and row["overlap"] and row["late_ms"] <= 20
    first, last = rows[0], rows[-1]
    controls = dict(
        service["controls"],
        common=first["valid"] and last["valid"],
        blocks=abs(first["blocks"] - last["blocks"]) <= 0.05 * first["blocks"],
    )
    pairs = [sorted(rows[i : i + 2], key=lambda r: r["arm"]) for i in range(1, 9, 2)]
    valid = [(a, b) for a, b in pairs if a["valid"] and b["valid"]]
    # Descriptive only. Report incomplete late intervals with their denominators.
    sensitivity = []
    for k in range(5):
        usable = [
            (a["windows"][k], b["windows"][k])
            for a, b in valid
            if min(len(a["windows"]), len(b["windows"])) > k
        ]
        sensitivity.append(
            {
                "start_ms": 150 + k * 100,
                "pairs": len(usable),
                "change_pct": median(100 * (b / a - 1) for a, b in usable)
                if usable
                else None,
            }
        )
    # Preserve the initial reduction error as a separately reported sensitivity.
    original_exclusions = [r["index"] for r in rows if r["first_rx_B"] < 223]
    result = {
        "order": order,
        "runs": rows,
        "controls": controls,
        "pairs": len(valid),
        "initial_223_exclusions": original_exclusions,
        "windows": sensitivity,
        "capacity_pass": False,
    }
    if not valid:
        return result
    changes = {
        k: median(100 * (b[k] / a[k] - 1) for a, b in valid)
        for k in (
            "blocks",
            "MiB_s",
            "elapsed_ms",
            "first_ms",
            "later_ms",
            "busy_ms",
            "hash_elapsed_ms",
            "hash_cpu_ms",
            "ticks_ms",
            "joint_proxy_ms",
            "p95_ms",
        )
    }
    p95 = median(b["p95_ms"] - a["p95_ms"] for a, b in valid)
    wins = sum(
        b["blocks"] > a["blocks"] and b["MiB_s"] >= 0.98 * a["MiB_s"] for a, b in valid
    )
    result.update(
        change_pct=changes,
        wins=wins,
        p95_delta_ms=p95,
        capacity_pass=all(controls.values())
        and len(valid) == 4
        and wins >= 3
        and changes["blocks"] >= 5
        and changes["MiB_s"] >= -2
        and changes["joint_proxy_ms"] <= 2
        and p95 <= max(1, 0.1 * median(a["p95_ms"] for a, b in valid)),
    )
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mirror", action="store_true", help="Replay the reversed pair order"
    )
    path = REPEAT if parser.parse_args().mirror else PUBLIC
    print(json.dumps(report(json.loads(path.read_bytes())), sort_keys=True, indent=2))
