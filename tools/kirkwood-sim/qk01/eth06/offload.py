# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline review of GE0 segmentation screens. No network control."""
import json
from pathlib import Path
from statistics import median

from .analysis import MIB, checked, require, verified
from .txcost import frame_balance

ORDER = ("native", "tso-off", "native", "both-off", "native")
LIMIT = 0.10


def irq_rates(row):
    """IRQ 30 guard. Rates use the NAS clock, not the client response time."""
    rates = []
    for cs, count in row["irq_intervals_cs_count"]:
        require(checked(cs) and checked(count) is not None, "IRQ interval")
        rates.append(count * 100 / cs)
    require(rates, "no IRQ coverage")
    return rates


def measurement(row):
    """Independent clocks. Process and global CPU are overlapping observations."""
    require(row["status"] == "complete" and all(row[k] is True for k in (
        "integrity", "profile_verified", "restore_verified", "guard_verified",
        "cleanup_verified", "postflight_verified", "eligible")), "unqualified")
    peak = max(irq_rates(row))
    require(peak <= 5500, "guard exceeded")
    amount = row["MiB"]
    mac = row["mac"]
    require(checked(mac["tx_packets"]) and checked(mac["good_frames_sent"]), "MAC counters")
    ticks = row["tx_ticks"]
    require(len(ticks) == 8 and all(checked(n) is not None for n in ticks), "ticks")
    active = sum(ticks[i] for i in (0, 1, 2, 5, 6))
    require(row["tx_hz"] == 100 and active > 0, "NAS CPU")
    require(row["acked_B"] == row["received_B"] == amount * MIB, "delivery")
    for key in ("receiver_body_ns", "tx_cpu_ns", "data_segments", "sent_B"):
        require(checked(row[key]), key)
    for key in ("irq", "dsack", "retrans", "retrans_B"):
        require(checked(row[key]) is not None, key)
    require(row["retrans"] <= row["data_segments"] and
            bool(row["retrans"]) == bool(row["retrans_B"]), "TCP counts")
    # Endpoint timing begins after the first complete 64 KiB.
    rate = (amount * MIB - 65536) * 8e3 / row["receiver_body_ns"]
    return dict(id=row["id"], profile=row["profile"], receiver_Mbit_s=rate,
                nas_busy_ms_MiB=active * 1000 / row["tx_hz"] / amount,
                process_ms_MiB=row["tx_cpu_ns"] / 1e6 / amount,
                retrans_B_per_sent_B=row["retrans_B"] / row["sent_B"],
                retrans_per_MiB=row["retrans"] / amount,
                retrans_per_data_segment=row["retrans"] / row["data_segments"],
                irq_per_MiB=row["irq"] / amount,
                guard_peak_irq_s=peak, balance=frame_balance(mac),
                frames_per_tx_packet=mac["good_frames_sent"] / mac["tx_packets"])


def screen(phase, rows):
    """The three native anchors gate both contrasts, once per offered load."""
    require(phase in ("matched4", "free") and len(rows) == 5, "phase")
    demand, size = (4, 32) if phase == "matched4" else (0, 128)
    measures = []
    for pos, (row, mode) in enumerate(zip(rows, ORDER), 1):
        require(row["id"] == f"eth06-ge0-seg-{phase}-{pos:02d}" and
                row["profile"] == mode, "window order")
        require(row["MiB"] == size and row["rate_MiB_s"] == demand, "work")
        measures.append(measurement(row))
    metrics = ["nas_busy_ms_MiB"]
    if phase == "free":
        metrics.append("receiver_Mbit_s")
    spread = {}
    for key in metrics:
        sample = [m[key] for m in measures[::2]]
        spread[key] = (max(sample) - min(sample)) / median(sample)
    valid = max(spread.values()) <= LIMIT
    pairs = []
    for i in (1, 3):
        case, left, right = measures[i], measures[i - 1], measures[i + 1]
        effect = None
        if valid:
            effect = {k: case[k] - (left[k] + right[k]) / 2 for k in
                      ("receiver_Mbit_s", "nas_busy_ms_MiB", "retrans_per_MiB")}
        pairs.append(dict(case=case["id"], controls=[left["id"], right["id"]], delta=effect))
    return dict(phase=phase, native_spread=spread, limit=LIMIT, comparable=valid,
                rows=measures, contrasts=pairs, fit_allowed=False, decisional=False)


def geometry_reference(rows):
    """Compare ratios only. Physical counts include all traffic on the port."""
    raw = verified(EVIDENCE.parent / "v1/segmentation.json",
                   "137fbdca1705ea9991f67b50dc5abed68b7887c1422d8ce8096a3f57d5b41076")
    cases = [c for c in json.loads(raw)["cases"] if c["rate_MiB_s"] == 4]
    ratios = {}
    for model in ("driver8", "driver32", "stack"):
        values = [c["variants"][model] for c in cases]
        ratio, = {v["tx_frames"] / v["tx_skb"] for v in values}
        ratios[model] = ratio
    observed = {}
    for setting in dict.fromkeys(ORDER):
        sample = [m["frames_per_tx_packet"] for m in rows if m["profile"] == setting]
        observed[setting] = [min(sample), max(sample)]
    return dict(model_frames_per_skb=ratios, port_frames_per_tx_packet_range=observed,
                calibration_allowed=False)


def replay(data):
    """Retain the interrupted arm as evidence with no extrapolated metrics."""
    fixed, free = data["matched4"], data["free"]
    require(not fixed["unstarted"] and len(free["rows"]) == 2, "series length")
    native, stop = free["rows"]
    require(native["id"] == "eth06-ge0-seg-free-01" and native["profile"] == "native"
            and native["MiB"] == 128 and native["rate_MiB_s"] == 0, "free reference")
    require(stop["id"] == "eth06-ge0-seg-free-02" and stop["profile"] == "tso-off"
            and stop["status"] == "interrupted" and stop["eligible"] is False
            and stop["guard_verified"] is False and stop["trigger"] == "irq-rate-limit"
            and stop["limit_per_s"] == 5500, "stop")
    require(all(stop[k] is True for k in ("profile_verified", "restore_verified",
                "cleanup_verified", "postflight_verified")), "unconfirmed restore")
    require(free["unstarted"] == [f"eth06-ge0-seg-free-{n:02d}" for n in (3, 4, 5)],
            "unstarted")
    rates = irq_rates(stop)
    require(stop["sample"] == len(rates) + 1 and rates[-1] > 5500
            and all(r <= 5500 for r in rates[:-1]), "IRQ stop")
    matched = screen("matched4", fixed["rows"])
    return dict(matched4=matched, geometry=geometry_reference(matched["rows"]),
                free=dict(reference=measurement(native), stop_irq_s=rates[-1],
                          comparable=False, contrast=None, unstarted=free["unstarted"]),
                source="physical", fit_allowed=False, decisional=False)


EVIDENCE = Path(__file__).resolve().parents[4] / "wiki/docs/testing/evidence/eth06/seg-v1"

if __name__ == "__main__":
    print(json.dumps(replay(json.loads((EVIDENCE / "observations.json").read_bytes())),
                     indent=2, sort_keys=True))
