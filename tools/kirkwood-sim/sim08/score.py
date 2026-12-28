"""Public replay. All statements of timing below concern the guest."""

from cmath import exp, pi
from itertools import pairwise
from statistics import median

from phy01.period import runs

from .governor import speed
from .measure import check


def peaks(gaps, threshold):
    # The PHY-01 grouping rule was specified for 49 full 1 MiB deliveries only.
    indices = runs(gaps, threshold * 10**6)[1]
    distance = [sum(gaps[i:j]) for i, j in pairwise(indices)]
    typical = median(distance) if distance else None
    return {
        "indices": indices,
        "step8": sum(j == i + 8 for i, j in pairwise(indices)),
        "median_ns": typical,
        "pass_time": len(indices) >= 4 and 850000000 <= typical <= 1150000000,
    }


def busy(ticks):
    # Linux user, nice, system, IRQ, softirq, steal. Exclude idle and iowait.
    return sum(ticks[:3] + ticks[5:8])


def score(row):
    ends = [0] + [r[2] for r in row["reads_ns"]]
    gaps = [b - a for a, b in pairwise(ends)]
    check(min(gaps) > 0 and ends[-1] <= row["duration_ns"])
    check(len(gaps) == (49 * 1024 + row["kib"] - 1) // row["kib"])
    ret = {
        "max_ns": max(gaps),
        "first_ns": gaps[0],
        "max_read": gaps.index(max(gaps)) + 1,
        "slow": sum(t > 150e6 for t in gaps),
        "duration_ns": row["duration_ns"],
        "get_MiB_s": round(49e9 / row["duration_ns"], 6),
        "cpu_get_ticks": busy(row["ticks_get"]),
        "cpu_total_ticks": busy(row["ticks_total"]),
    }
    if row["kib"] == 1024:
        ret.update(p150=peaks(gaps, 150), p200=peaks(gaps, 200))
    if "md" in row:
        m = row["md"]
        check(m["completed_64K"] == 8191 and len(m["blocks_per_read"]) == len(gaps))
        check(all(0 <= a <= b <= c <= 8191 for a, b, c in m["blocks_per_read"]))
        check(all(x >= 1048448 for x in row["member_sectors_total"]))
        check(len(m["sleeps_ns"]) == m["wait"]["1"][0] and m["minimum_KiB_s"] == [1000])
        check(row["duration_ns"] > 6e9)
        for args in m["decisions"]:
            _, tick, current, minimum, maximum, mark, ref, hi, _, high, done, upper = (
                args
            )
            check(not (hi or high or upper) and current > max(minimum, maximum))
            check(
                current
                == speed(
                    done,
                    ref,
                    (tick - mark) & 0xFFFFFFFF,
                    100,
                    fine=row["profile"] in ("fine", "smooth", "tight"),
                )
            )
        times = [t for t in ends[1:] if t < 6e9]
        ret.update(
            delivery_f1=round(
                abs(sum(exp(2j * pi * t / 1e9) for t in times)) / len(times), 6
            ),
            md_MiB_s=round(8191 / 16 * 1e9 / m["duration_ns"], 6),
            peak_100ms_MiB=m["peak_blocks_100ms"] / 16,
            f1=m["harmonics"][1],
            sleeps=len(m["sleeps_ns"]),
            rate_long_short=[
                [round(n * 1e9 / (16 * t), 3) for n in (a, b)] if t else []
                for _, t, a, b in m["exposure"]
            ],
        )
    return ret


def compare(a, b):
    keys = (
        "max_ns",
        "duration_ns",
        "get_MiB_s",
        "cpu_get_ticks",
        "cpu_total_ticks",
        "md_MiB_s",
        "peak_100ms_MiB",
        "sleeps",
    )
    result = {k: round((b[k] / a[k] - 1) * 100, 4) for k in keys}
    result["pass_all"] = (
        b["max_ns"] <= 0.85 * a["max_ns"]
        and b["duration_ns"] * 0.95 <= a["duration_ns"]
        and b["md_MiB_s"] >= 0.95 * a["md_MiB_s"]
    )
    return result


def report(extracted):
    data = {}
    for boot, run in extracted.items():
        for i, row in enumerate(run["rows"]):
            data[f"{boot}-{i}"] = score(row)
    contrasts = {}
    for name in (
        "short1",
        "fine1",
        "smooth1",
        "short2",
        "fine2",
        "smooth2",
        "tight3",
        "tight4",
    ):
        a = "native" + name[-1]
        ar, br = (extracted[key]["rows"][0] for key in (a, name))
        check(all(ar[k] == br[k] for k in ("cap", "lead_ms", "kib")))
        contrasts[name] = compare(data[a + "-0"], data[name + "-0"])
    curve = extracted["curve"]["rows"]

    def points(rows):
        return [(len(r["reads_ns"]), r["duration_ns"]) for r in rows if not r["cap"]]

    (n, t), (m, u) = (points(curve)[i] for i in [0, -1])
    slope = (u - t) / (m - n)
    fixed = {
        "apparent_ns_per_request": round(slope),
        "residuals_ns": [
            [count, round(duration - t - (count - n) * slope)]
            for count, duration in points(curve)[1:-1]
            + points(extracted["sizes"]["rows"])
        ],
    }
    return {"rows": data, "delta_percent": contrasts, "curve": fixed}
