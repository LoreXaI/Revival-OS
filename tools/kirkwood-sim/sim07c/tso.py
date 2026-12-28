# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07C. Distinguish ACK steps, TSO batches, ring occupancy and reclaim."""

import json
from collections import Counter
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parents[2] / "wiki/docs/testing/evidence/eth06"
MSS = 1448
BINS = (0, 1, 16, 64, 148, 256, 295, 384)
DRIVER = "variant/drivers/net/ethernet/marvell/mv643xx_eth.c"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def hist(values):
    return {str(k): n for k, n in sorted(Counter(values).items())}


def extract(root):
    """Private read-only replay on the existing ETH-06 archive."""
    from eth06.f25.sim.decoder.poll_decode import capture
    from eth06.peer92.decode import decode
    from eth06.peer92.replay import flow
    from eth06.t0_85.capture import FIELDS

    sources = {}

    def public(name):
        p = EVIDENCE / name
        sources[name] = digest(p)
        return json.loads(p.read_bytes())

    prep = public("t0-85-prep-v1/manifest.json")["sources"]
    config = root / "a/napi96/ref/obj/.config"
    sources["config"] = digest(config)
    check(
        sources["config"]
        == prep["h3_config"]
        == public("cache-91-v1/link.json")["config_sha256"],
        "config",
    )
    cfg = config.read_text().splitlines()
    for setting in (
        "MV643XX_ETH=y",
        "PREEMPT_NONE=y",
        "MAX_SKB_FRAGS=17",
        "HZ=100",
        'DEFAULT_TCP_CONG="cubic"',
    ):
        check("CONFIG_" + setting in cfg, "setting")
    for revision, name in (
        ("85", f"f6-89-driver/arm/original/{DRIVER}"),
        ("89", f"f6-89-driver/arm/{DRIVER}"),
        ("90", "f6-90-cache/v2/pass/mv643xx_eth.c"),
        ("91R4", "f6-91/r4/arm/mv643xx_eth.c"),
    ):
        p = root / "a" / name
        sources[revision] = digest(p)
        text = p.read_text()
        for fragment in (
            "#define MV643XX_MAX_TSO_SEGS 100",
            "DEFAULT_TX_QUEUE_SIZE\t512",
            "netif_set_tso_max_segs(dev, MV643XX_MAX_TSO_SEGS)",
            "if (work_tbd > 16)",
            "txq->tx_desc_count > b->total.peak",
            "data_left = min_t(int, skb_shinfo(skb)->gso_size, total_len)",
        ):
            check(fragment in text, "driver")
    check(sources["85"] == prep["T0.c"], "T0")
    bank85 = public("t0-85-v1/observed.json")["windows"][1]
    check(bank85["status"] == "complete" and bank85["index"] == 2, "85")
    series = [
        (
            "85-single",
            root
            / "b/vendor85/eth06-t0-85-val-r2/eth06-t0-85-val-r2-t0-tx-single/capture",
            bank85["bank"],
        )
    ]
    for case in public("val-94-v1/validation.json")["cases"]:
        if case["case"].startswith("tx-"):
            folder = "eth06-t0-89-val-t0-" + case["case"]
            series.append(
                (
                    "94-" + case["case"][3:],
                    root / "a/f6-94/joint/eth06-t0-89-val" / folder / "capture",
                    case,
                )
            )
    banks = []
    for name, p, meta in series:
        bank = capture(
            (p / "t0.txt").read_text(), (p / "poll.bin").read_bytes(), 256, False
        )
        for key in ("page_sha256", "stream_sha256", "stride", "lost"):
            check(bank[key] == meta[key], key)
        check(bank["ifindex"] == 2 and bank["bank"] == 0 and not bank["lost"], "GE0")
        totals = {
            field: value
            for tag, labels in FIELDS.items()
            for field, value in zip(labels.split(), bank["metadata"][tag], strict=True)
        }
        check(totals == meta.get("totals", meta.get("internal")), "raw counters")
        banks.append(
            {
                "name": name,
                "page_sha256": meta["page_sha256"],
                "stream_sha256": meta["stream_sha256"],
                "totals": totals,
                "fill": bank["metadata"]["fill"],
                "drain": bank["metadata"]["drain"],
                "stride": bank["stride"],
                "sample": [
                    [r["tx_desc"], r["queue_lock_calls"]] for r in bank["polls"]
                ],
            }
        )
    base = root / "b/f6-p4-peer-diagnostic/eth06-f6-92-p4-igb-01"
    igb = public("physical-94-v1/igb.json")
    binary = base / "capture.bin"
    sources["igb"] = digest(binary)
    check(sources["igb"] == igb["capture_sha256"], "PC metadata")
    sensor = base / "on-observer.json"
    sources["observer"] = digest(sensor)
    meta = json.loads(sensor.read_bytes())["capture"]
    check(
        meta["ready"]["hooks"] == ["napi_gro_receive_entry", "net_dev_start_xmit"],
        "hook",
    )
    packets, timers = decode(binary.read_bytes(), meta, meta["stopped"]["client_port"])
    client, server = flow(packets, block=None)
    observer = igb["observer"]
    check(
        not timers
        and not server["open_gap"]
        and not server["repeated_B"]
        and server["unique_B"] == observer["observed_server_B"]
        and server["events"][-1]["flags"] & 1,
        "coverage",
    )
    data = [e for e in server["events"] if e["payload_B"]]
    check(
        len(data) == observer["data_events"]
        and max(e["payload_B"] for e in data) == MSS,
        "samples",
    )
    peer = {
        "acks": [e["ack"] for e in client["events"] if e["ack"] is not None],
        "payload_B": hist(e["payload_B"] for e in data),
        "gso": hist(e["gso"] for e in data),
        "spans": [r["range_B"] for r in observer["delivery"]],
        "unique_B": server["unique_B"],
    }
    poll = public("t0-85-v1/poll.json")["target_packets_per_poll"]
    return {
        "schema": "sim07c-tso-witness-v1",
        "sources": sources,
        "banks": banks,
        "peer": peer,
        "rx_poll85": poll,
    }


def ack_steps(peer):
    acks = peer["acks"]
    spans = peer["spans"]
    check(
        len(spans) == 49
        and 0 <= spans[0][0]
        and spans[-1][1] <= peer["unique_B"]
        and all(b - a == (1 << 20) + 136 for a, b in spans)
        and all(x[1] <= y[0] for x, y in pairwise(spans)),
        "READ ranges",
    )
    check(acks[0] == 0 and acks[-2:] == [peer["unique_B"], peer["unique_B"] + 1], "FIN")
    check(
        sum(int(n) * count for n, count in peer["payload_B"].items())
        == peer["unique_B"]
        and sum(peer["gso"].values()) == sum(peer["payload_B"].values()),
        "payload",
    )
    groups = {
        key: [] for key in ("read47", "other_reads", "outside", "unchanged", "fin")
    }
    per_read = [[] for _ in spans]
    for a, b in pairwise(acks):
        check(a <= b, "ACK regression")
        key = "outside"
        if a == b:
            key = "unchanged"
        elif b > peer["unique_B"]:
            key = "fin"
        else:
            for i, (lo, hi) in enumerate(spans):
                if lo <= a and b <= hi:
                    key = "read47" if i == 46 else "other_reads"
                    per_read[i].append(b - a)
                    break
        groups[key].append(b - a)
    return {
        "n": len(acks) - 1,
        "all_B": hist(b - a for a, b in pairwise(acks)),
        "by_group_B": {k: hist(v) for k, v in groups.items()},
        "per_read": [
            {
                "read": i + 1,
                "n": len(v),
                "mss15": v.count(15 * MSS),
                "mss16": v.count(16 * MSS),
                "covered_B": sum(v),
            }
            for i, v in enumerate(per_read)
        ],
    }


def slots(bank):
    """Relaxation. Every accepted TSO skb contributes at least two slots per segment."""
    t = bank["totals"]
    check(
        len(bank["fill"]) == len(BINS)
        and sum(bank["fill"]) == t["xmit"]
        and sum(bank["drain"]) == t["reclaim_locks"],
        "occupancy",
    )
    check(
        not any(
            t[k]
            for k in (
                "busy",
                "drop",
                "forced",
                "map_tso_fail",
                "map_head_fail",
                "map_frag_fail",
                "small",
            )
        ),
        "TX anomaly",
    )
    check(
        t["ie_tso"] == t["tso"] == t["xmit"] - t["map_head_ok"]
        and t["segments"] == t["coherent_reclaim"] <= t["map_tso_ok"]
        and t["descriptors"]
        == t["tx_desc"]
        == t["segments"] + t["map_tso_ok"] + t["map_head_ok"] + t["map_frag_ok"],
        "descriptors",
    )
    caps = []
    for n, lo, hi in zip(bank["fill"], BINS, (*BINS[1:], t["peak"] + 1), strict=True):
        check(n >= 0 and (not n or 0 < lo <= t["peak"]), "peak")
        caps.extend([min(100, min(t["peak"], hi - 1) // 2)] * n)
    # Giving the largest occupancy bins to TSO maximizes its possible capacity.
    check(0 < t["tso"] <= len(caps), "TSO population")
    caps = caps[-t["tso"] :]
    check(caps and min(caps) >= 2 and sum(caps) >= t["segments"], "segment capacity")
    return caps


def witness(bank, caps, target=None):
    """Construct one integer partition, without assigning chronology."""
    t = bank["totals"]
    fixed = [2 for cap in caps if cap < 17]
    if target is not None:
        fixed.extend([target] * 35)
    n = len(caps) - len(fixed)
    check(n > 0, "insufficient groups")
    q, r = divmod(t["segments"] - sum(fixed), n)
    lengths = fixed + [q] * (n - r) + [q + 1] * r
    check(
        sum(lengths) == t["segments"]
        and all(2 <= n <= cap for n, cap in zip(lengths, caps, strict=True)),
        "partition",
    )
    check(
        sum(n < cap for n, cap in zip(lengths, caps, strict=True))
        >= t["map_tso_ok"] - t["segments"],
        "extra mapping capacity",
    )
    return hist(lengths)


def bound(bank):
    t = bank["totals"]
    caps = slots(bank)
    available = sum(min(cap, 16) for cap in caps)
    above = 0
    for cap in reversed(caps):
        if available >= t["segments"]:
            break
        available += max(0, cap - 16)
        above += 1
    sample = bank["sample"]
    check(
        bank["stride"] == 97
        and len(sample) == (t["polls"] + 96) // 97
        and all(0 <= n <= 16 * locks for n, locks in sample),
        "poll",
    )
    return {
        "name": bank["name"],
        "tso": t["tso"],
        "segments": t["segments"],
        "peak": t["peak"],
        "mean_segments": t["segments"] / t["tso"],
        "max_segments": max(caps),
        "at_least_above16": above,
        "at_least_below15": sum(c < 15 for c in caps),
        "descriptors": t["descriptors"],
        "extra_mappings": t["map_tso_ok"] - t["segments"],
        "ordinary": t["map_head_ok"] + t["map_frag_ok"],
        "fill": bank["fill"],
        "sampled_tx_desc": hist(n for n, locks in sample),
        "partitions": {str(k): witness(bank, caps, k) for k in (None, 15, 16)},
    }


def report(data):
    check(
        data["schema"] == "sim07c-tso-witness-v1"
        and [r["name"] for r in data["banks"]] == ["85-single", "94-single", "94-pair"],
        "banks",
    )
    return {
        "schema": "sim07c-tso-v1",
        "fit_allowed": False,
        "per_skb_observed": False,
        "banks": [bound(r) for r in data["banks"]],
        "ack_steps": ack_steps(data["peer"]),
        "rx_poll85": data["rx_poll85"],
        "rx_pre_gro_gso": data["peer"]["gso"],
    }
