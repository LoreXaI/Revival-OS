"""Descriptive decomposition only. Global ticks and worker counters overlap."""
from .stock import rate, require


def clipped(intervals, end):
    return [(max(0, s), min(e, end)) for s, e in intervals if s < end and e > 0]


def union_ns(intervals):
    total = edge = 0
    for s, e in sorted(intervals):
        require(0 <= s < e, "invalid exposure")
        total += max(0, e-max(s, edge))
        edge = max(edge, e)
    return total


def account(row, spans):
    require(row["id"] == spans["id"], "mixed samples")
    ticks = row["ticks"]
    w = spans["worker_delta"]
    require(w["user"]+w["system"] == row["worker_ticks"] and not w["majflt"], "worker")
    busy = rate(row)["busy_ns"]//10**7
    end = row["elapsed_ns"]
    data = dict(busy=busy, user=ticks[0]+ticks[1], system=ticks[2], idle=ticks[3],
                iowait=ticks[4], irq=ticks[5], softirq=ticks[6], worker=row["worker_ticks"],
                worker_system=w["system"], worker_user=w["user"],
                other_busy_est=busy-row["worker_ticks"], other_system_est=ticks[2]-w["system"],
                minflt=w["minflt"], elapsed_ns=end, retrans=row["nas"]["delta"]["total_retrans"])
    # Wall-clock overlap of requests. The two observers may be waiting together.
    fourth, fifth = row["sink"][3:5]
    data["pause_4_5_ns"] = fifth-fourth
    for name in ("health", "dashboard"):
        data[name+"_4_5_ns"] = union_ns(clipped([(a-fourth, b-fourth) for a,b in spans[name]], fifth-fourth))
    data["client_ticks"] = sum(spans["pc_process_delta"][k] for k in ("user", "system"))
    data["tcp_busy_us"] = row["nas"]["delta"]["busy_time"]
    ranges = []
    for key in ("health", "dashboard", "irq"):
        part = clipped(spans[key], end)
        data[key+"_requests"] = len(part)
        data[key+"_overlap_ns"] = union_ns(part)
        ranges.extend(part)
    data["observer_union_ns"] = union_ns(ranges)
    require(spans["covered_ns"] == data["observer_union_ns"], "union drift")
    return data


def report(rows, exposure):
    require(len(rows) == len(exposure) == 12, "missing samples")
    data = [account(r, s) for r, s in zip(rows, exposure)]
    paired = [{k: b[k]-a[k] for k in a} for a, b in zip(data[::2], data[1::2])]
    return dict(order=[r["id"] for r in rows], values=data, second_minus_first=paired,
                ticks_per_second=100, causal=False, fit_allowed=False)
