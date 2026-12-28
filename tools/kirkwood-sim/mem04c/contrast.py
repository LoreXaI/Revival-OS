# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the limits of the storage geometry, the two heat histories and TCP admission."""

from statistics import median

from sim07c.ackclock import simulate

from . import check
from .arm import comparison


def score(group, model):
    rows = []
    for mode, dose in [("A", "16384"), ("X", "1024")]:
        for op, obs in group[mode].items():
            ref = model[op][dose]
            for i, (r, s) in enumerate(zip(obs["reads"], obs["sectors"], strict=True)):
                rows.append(
                    dict(
                        mode=mode,
                        op=op,
                        order=i % 2,
                        ram=[96, 192, 144][i // 2],
                        exact_KiB=s == 2 * ref["submitted_KiB"],
                        compact=r == ref["compact"],
                        enclosed=ref["compact"] <= r <= ref["dispersed"],
                    )
                )
    return {
        f"{mode}_{scope}": dict(
            n=len(part),
            **{
                k: sum(r[k] for r in part) for k in ("exact_KiB", "compact", "enclosed")
            },
            exceptions=[
                [r["op"], r["ram"], r["order"]]
                for r in part
                if not r["exact_KiB"] or not r["enclosed"]
            ],
        )
        for mode in ("A", "X")
        for scope in ("all", "144")
        for part in [
            [
                r
                for r in rows
                if r["mode"] == mode and (scope == "all" or r["ram"] == 144)
            ]
        ]
    }


def cache(data):
    # Diagnostic rules, no fitted threshold. MemAvailable includes reclaimable pages.
    out = []
    for r in data["cache"]:
        working = (24 + r["dose"]) * 1024
        ratio = working / r["available_KiB"]
        hot = r["hot_pages"]
        out.append(
            dict(
                ram=r["ram"],
                dose=r["dose"],
                op=r["op"],
                prior=r["prior"],
                ratio=ratio,
                hot=hot,
                reuse_sectors=r["more_sectors"],
                total_ok=(working <= r["MemTotal_KiB"]) == (hot == 6144),
                available_ok=(ratio <= 1) == (hot == 6144),
                history_ok=(ratio <= 1 or r["prior"] == 2) == (hot == 6144),
            )
        )
    return dict(
        observed=out,
        partial=sum(r["hot"] not in (0, 6144) for r in out),
        **{
            f"{k}_correct": sum(r[k + "_ok"] for r in out)
            for k in ["total", "available", "history"]
        },
    )


def effects(groups):
    out = {}
    for mode, ops in groups.items():
        out[mode] = {}
        for op, x in ops.items():
            out[mode][op] = {}
            for k, shifts in x.items():
                if not k.endswith("_vs_A_pct") or not shifts:
                    continue
                sign = 1 if k.startswith("reader_MiB_s") else -1
                out[mode][op][k] = dict(
                    median=median(shifts),
                    better=sum(sign * v > 0 for v in shifts),
                    at_least_5=sum(sign * v >= 5 for v in shifts),
                    flips=sum(a * b < 0 for a, b in zip(shifts[::2], shifts[1::2]))
                    if len(shifts) == 6
                    else None,
                )
    return out


def pressure():
    # Bound speculative data by completed but unconsumed pages. No inferred device times.
    rows = []
    for window in (128, 256, 512, 1024):
        for clients in (1, 4, 16):
            for consume in (128, 1024):
                submitted = ((consume + window - 1) // window) * window
                rows.append(
                    dict(
                        window_KiB=window,
                        clients=clients,
                        consume_each_KiB=consume,
                        peak_batch_KiB=window * clients,
                        abandoned_disjoint_KiB=clients * (submitted - consume),
                        abandoned_same_KiB=submitted - consume,
                        used_fraction=consume / submitted,
                    )
                )
    # Reuse G13. A ready batch replenishes the next as its last byte is produced.
    # No equation dividing the observed IRQ cost among requests.
    clocks = []
    for kib in (128, 512, 1024):
        for spacing in (0, 110000):
            for period, credit in (
                (16000, 32),
                (192000, 32),
                (192000, 8),
                (1000000, 128),
            ):
                n = kib * 1024 // 1448
                r = simulate(count=n, production=spacing, period=period, credit=credit)
                clocks.append(
                    dict(
                        batch_KiB=kib,
                        segments=n,
                        tail_excluded_B=kib * 1024 - n * 1448,
                        period_ns=period,
                        credit=credit,
                        spacing_ns=spacing,
                        **{
                            k: r[k]
                            for k in (
                                "first_drop",
                                "peak_used",
                                "largest_release",
                                "tx_peak20_after_initial",
                                "completion_ns",
                                "acks",
                            )
                        },
                    )
                )
    return dict(abandonment=rows, G13_isolated_full_MSS=clocks)


def report(old, control, new, geometry, profile):
    data = dict(
        legacy=historical(),
        control=comparison(control),
        profiles={},
        sensitivity=pressure(),
    )
    for name, d in [("original", old), ("shifted", new)]:
        data["profiles"][name] = dict(
            score=score(d["groups"], geometry["guest_prefix_KiB"]),
            whole=whole(d["cache"]),
            cache=cache(d),
            effects=effects(d["groups"]),
        )
    data["counterfactual_ratio_152MiB_96"] = [
        152 * 1024 / v for v in profile["measured"]["available_KiB"]
    ]
    w = new["groups"]["W"]["E"]
    d = new["groups"]["A"]["D"]
    check(w["pairs"] == d["pairs"] == 6)
    data["repeat_checks"] = dict(
        warm_gain_lt20=median(w["reader_MiB_s_vs_A_pct"]) < 20,
        D_reverse_median_le50=median(d["reader_MiB_s_vs_A_pct"][1::2]) <= 50,
    )
    for k in "FG":
        row = new["groups"]["D"][k]
        data["repeat_checks"][k] = dict(
            fewer_disjoint=all(
                x < y
                for x, y in zip(
                    row["reads"], new["groups"]["D"]["A"]["reads"], strict=True
                )
            ),
            cold_cost_down=median(new["groups"]["A"][k]["process_ms_MiB_vs_A_pct"]) < 0,
            attenuated=median(row["process_ms_MiB_vs_A_pct"])
            > median(new["groups"]["A"][k]["process_ms_MiB_vs_A_pct"]),
        )
    return data


def whole(rows):
    by_key = {(r["ram"], r["prior"], r["op"]): r for r in rows if r["dose"] == 128}
    pairs = [
        (by_key[ram, p, "A"], by_key[ram, p, "B"])
        for ram in [96, 192, 144]
        for p in (1, 2)
    ]
    check(
        all(r["sectors"] == 262144 and not r["writes"] for pair in pairs for r in pair)
    )
    results = {}
    for i, op in enumerate("AB"):
        series = [pair[i] for pair in pairs]
        results[op] = dict(
            logical_MiB=768,
            reads=sum(r["reads"] for r in series),
            merges=sum(r["merges"] for r in series),
            busy_ticks=sum(r["busy_ticks"] for r in series),
            process_ms_MiB=sum(r["process_ms_MiB"] for r in series) / len(series),
            scan_MiB_s=len(series) / sum(1 / r["reader_MiB_s"] for r in series),
        )
    results["saved_ticks"] = [a["busy_ticks"] - b["busy_ticks"] for a, b in pairs]
    results["effective_us_per_read_removed"] = (
        10000
        * sum(results["saved_ticks"])
        / (results["A"]["reads"] - results["B"]["reads"])
    )
    return results


def historical():
    from mem04.storage import ORDER

    from . import E, read, sha

    path = E / "mem04/v1/storage.json"
    check(
        sha(path) == "3046a701c83f8468adac5874ad67738adf0556a6a785d6651dcce01b3c16b876"
    )
    sessions = []
    for order, entry in read(path)["series"].items():
        for ram, boot in entry["boots"].items():
            for n, op in enumerate(ORDER):
                phases = boot["phases"][5 * n : 5 * n + 5]
                (item,) = [p for p in phases if p["file"] == [1, 0, 128]]
                check(op == item["policy"])
                changes = [
                    b - a
                    for a, b in zip(
                        item["pre"]["sdb"], item["post"]["sdb"], strict=True
                    )
                ]
                ticks = [
                    b - a
                    for a, b in zip(
                        item["pre"]["cpu"], item["post"]["cpu"], strict=True
                    )
                ]
                sessions.append(
                    dict(
                        order=order,
                        ram=int(ram),
                        index=n,
                        op=op,
                        reads=changes[0],
                        merges=changes[1],
                        sectors=changes[2],
                        busy_ticks=sum(ticks[:3] + ticks[5:8]),
                        cpu_ns=item["cpu_ns"],
                        elapsed_ns=item["end_ns"] - item["start_ns"],
                        active_ns=sum(r["end_ns"] - r["start_ns"] for r in phases),
                        whole_ns=phases[-1]["end_ns"] - phases[0]["start_ns"],
                    )
                )
    table = {}
    for op in sorted(set(ORDER)):
        rows = [r for r in sessions if r["op"] == op]
        check(len(rows) == 8 and all(x["sectors"] == 262144 for x in rows))
        counts = {
            k: sum(r[k] for r in rows)
            for k in ("reads", "merges", "sectors", "busy_ticks")
        }
        counts["process_ms_MiB"] = sum(x["cpu_ns"] for x in rows) / 1024e6
        for key in ["elapsed", "active", "whole"]:
            counts[key + "_MiB_s"] = (
                (1024 if key == "elapsed" else 8 * 208)
                * 1e9
                / sum(r[key + "_ns"] for r in rows)
            )
        table[op] = counts
    return dict(sha256=sha(path), sessions=sessions, totals=table)
