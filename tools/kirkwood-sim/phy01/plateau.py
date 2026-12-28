# SPDX-License-Identifier: GPL-3.0-or-later
"""Native RAID1, no intervention. Input windows are complete, ordered epochs.
All costs include sampling and other work. No admission or causal decisions.
"""
from .monitor96 import frame, reduce_window, require, sub, uint

NATIVE = ("1000 (system)", "200000 (system)")


def epoch(samples):
    r = reduce_window(samples)
    require(r["limits_KiB_s"] == NATIVE, "separate cap protocol")
    a,b = samples[0],samples[-1]
    # /proc/uptime is truncated to hundredths of seconds. Bound both reads.
    short = b["uptime"] - a["uptime_end"] - .01
    long = b["uptime_end"] - a["uptime"] + .01
    require(short > 0, "clock ambiguity")
    r["duration_bounds_s"] = [short, long]
    r["busy_wall_s"] = (sum(r["cpu_ticks"])-sum(r["cpu_ticks"][3:5]))/100
    r["accounted_s"] = sum(r["cpu_ticks"])/100
    r["tick_span_residual_s"] = r["accounted_s"] - r["span_s"]
    if any("eth0_net_dev" in s for s in samples):
        for s in samples:
            require(s.get("smb_nfs_connections")==[0,0],"unexpected connection")
            require(len(s["eth0_net_dev"])==16 and all(uint(n) for n in s["eth0_net_dev"]), "net counters")
        differences = [[sub(i,j) for i,j in zip(x["eth0_net_dev"],y["eth0_net_dev"])]
                       for x,y in zip(samples,samples[1:])]
        r["net_dev_delta"]=[sum(c) for c in zip(*differences)]
    for label in ("irq","softirq"):
        r[label+"_groups"]={}
        for group in ("eth","storage","cesa"):
            v=[s[label].get(group) for s in samples]
            r[label+"_groups"][group] = (sum(sub(x,y) for x,y in zip(v,v[1:]))
                                         if all(uint(x) for x in v) else None)
    if r["action"] == "check":
        require(not r["member_stalled"] and r["progress_KiB"] > 0, "stalled")
        mib = r["progress_KiB"]/1024
        r["endpoint_bounds_MiB_s"] = [mib/long, mib/short]
        r["members_MiB_s"] = [m["read_sectors"]/2048/r["span_s"] for m in r["members"]]
        r["first_half_MiB_s"], r["last_half_MiB_s"] = [
            (y["done_kib"] - x["done_kib"])/1024/(y["uptime"] - x["uptime"])
            for x,y in ((a,samples[len(samples)//2]),(samples[len(samples)//2],b))
        ] if len(samples) >= 3 else (None,None)
        r["target_40s"] = short >= 40
        r["kernel_max_MiB_s"] = max((x["sync_speed"]/1024 for x in samples
                                     if x["sync_speed"] is not None),default=None)
    return r


def isolated(before,solo,after):
    """One check and the two idle backgrounds. Do not mix boots or clocks."""
    windows = (before,solo,after)
    left,run,right = (epoch(x) for x in windows)
    require([x["action"] for x in (left,run,right)]==["idle","check","idle"], "order")
    for x,y in zip(windows,windows[1:]):
        require(frame(x[-1],False)[0][:2] == frame(y[0],False)[0][:2] and
                x[-1]["uptime_end"] < y[0]["uptime"], "inter-window identity")
    nominal = run["global_busy_ms_per_check_MiB"]
    return dict(schema="phy01-native-1", before=left, solo=run, after=right,
        background_sensitivity_ms_per_MiB=[
            nominal-1000*r["busy_wall_s"]/r["span_s"]/run["mdstat_MiB_s"] for r in (left,right)],
        above_ten=run["endpoint_bounds_MiB_s"][0]>10,
        limits="Whole epoch costs. Timing bounds use sample width only. Idle brackets are not matched service controls. No instantaneous attribution, MD sleeps or peak capacity inferred.")


def screen(before,solo,after):
    """Fixed primary screen for the dedicated 96 native-only control."""
    result = isolated(before,solo,after)
    windows=(before,solo,after)
    all_frames=[x for w in windows for x in w]
    for a,b in zip(windows,windows[1:]):
        reduce_window_identity(a[-1],b[0])
    run=result["solo"]
    criteria = dict(coverage=list(map(len,windows))==[2,9,2],
        elapsed=run["target_40s"], gap=all(result[m]["longest_gap_s"] <= 9
            for m in ("before","solo","after")), progress=run["stalled_segments"]==0 and
            not run["member_stalled"], balance=abs(run["balance_error_pct"])<=2,
        network=all(f.get("smb_nfs_connections")==[0,0] and len(f.get("eth0_net_dev",[]))==16
                    for f in all_frames))
    result.update(screen=criteria, primary_metrics_complete=all(criteria.values()),
                  client_scope="Sampled 445/2049 ESTABLISHED only. Network read follows MD snapshot.")
    return result


def reduce_window_identity(a,b):
    # Cross-edge regressions only, no attribution across MD transitions.
    for field in ("irq","softirq"):
        sub(a[field]["total"],b[field]["total"])
    for x,y in zip(a["cpu"][:8],b["cpu"][:8]):
        sub(x,y)
    for x,y in zip([a["array_stat"]]+[d["stat"] for d in a["members"]],
                   [b["array_stat"]]+[d["stat"] for d in b["members"]], strict=True):
        for i in range(11):
            if i != 8:
                sub(x[i],y[i])
    if a.get("eth0_net_dev") and b.get("eth0_net_dev"):
        for x,y in zip(a["eth0_net_dev"],b["eth0_net_dev"], strict=True):
            sub(x,y)


def timeline(samples):
    """Diagnostic increments inside one already admitted epoch. No cropping or fit."""
    total = reduce_window(samples)
    base = samples[0]["uptime"]
    segments = []
    for a, b in zip(samples, samples[1:]):
        pair = reduce_window([a, b])
        row = dict(start_s=round(a["uptime"]-base, 3), end_s=round(b["uptime"]-base, 3),
                   progress_KiB=pair.get("progress_KiB"), logical_MiB_s=pair["mdstat_MiB_s"],
                   kernel_endpoint_KiB_s=b["sync_speed"], busy_pct=pair["busy_pct"],
                   iowait_pct=pair["iowait_pct"], cpu_ticks=pair["cpu_ticks"],
                   array_sectors=pair["array"]["read_sectors"],
                   members=[{key: disk[key] for key in ("read_ios","read_sectors","mean_queue","read_ms_per_io")}
                            for disk in pair["members"]])
        row["available_KiB"] = b.get("mem_available_kib")
        if "eth0_net_dev" in a and "eth0_net_dev" in b:
            row["network_bytes"] = [sub(a["eth0_net_dev"][i], b["eth0_net_dev"][i]) for i in (0, 8)]
        segments.append(row)
    if total["action"] == "check":
        require(sum(x["progress_KiB"] for x in segments) == total["progress_KiB"], "progress")
    return segments


def transition(left, right):
    """Counters over the unsampled gap, including intervening work of unknown origin."""
    reduce_window_identity(left, right)
    def counters(a, b):
        out = {k: sub(a[i], b[i]) for i, k in
               [(0, "read_ios"), (2, "read_sectors"), (4, "write_ios"), (6, "write_sectors")]}
        out["flush_ios"] = sub(a[15], b[15]) if min(len(a),len(b)) >= 17 else None
        return out
    return dict(span_s=round(right["uptime"]-left["uptime"], 3),
                array=counters(left["array_stat"], right["array_stat"]),
                members=[counters(a["stat"], b["stat"])
                         for a,b in zip(left["members"],right["members"],strict=True)])
