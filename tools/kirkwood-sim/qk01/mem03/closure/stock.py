"""Recompute the nine stock repeatability checks independently from paired endpoints."""
from statistics import median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def rate(row):
    ns = row["elapsed_ns"]
    frames, sink = row["frames"], row["sink"]
    require([x[0] for x in frames] == [8388608]*6 + [1048576], "geometry")
    require(len(sink) == 7 and all(0 <= start < end <= t <= ns
                                  for (_, start, end), t in zip(frames, sink)), "frame bounds")
    gaps = [b-a for a, b in zip([0]+sink, sink+[ns])]
    require(min(gaps) >= 0, "sink order")
    ticks = row["ticks"]
    require(len(ticks) == 8 and min(ticks) >= 0, "cpu counters")
    times = sorted(row["dashboard_ns"])
    require(len(times) >= 3 and times[0] > 0, "dashboard coverage")
    return dict(elapsed_ns=ns, max_pause_ns=max(gaps),
                max_frame_ns=max(y-x for _, x, y in frames),
                first_response_ns=frames[0][2], dashboard_p95_ns=times[(95*len(times)-1)//100],
                busy_ns=sum(ticks[i] for i in (0, 1, 2, 5, 6))*10**7,
                worker_busy_ns=row["worker_ticks"]*10**7,
                peak_rss_kib=row["peak_rss_kib"], retained_kib=row["retained_kib"])


def report(rows, spec):
    require([r["id"] for r in rows] == [f"m03c-solo-aa-{n:02}-{j}"
                                       for n in range(1, 7) for j in (1, 2)], "stock pairing")
    data = [rate(row) for row in rows]
    metrics = {}
    for key in data[0]:
        opt = (spec["inherited"] | spec["added"])[key]
        values = [r[key] for r in data]
        diff = [b-a for a, b in zip(values[::2], values[1::2])]
        limit = max(opt["floor"], max(map(abs, diff)))
        cap = opt.get("cap")
        if cap is None:
            cap = int(median(values)*opt["max_ppm"]//10**6)
        metrics[key] = dict(values=values, paired=diff, cap=cap, margin=limit,
                            outside=limit > cap, drift=values[-1]-values[0],
                            drift_exceeded=abs(values[-1]-values[0]) > limit)
    tcp = []
    for r in rows:
        sender, peer = (r[host]["delta"] for host in ("nas", "pc"))
        n, b = sender["total_retrans"], sender["bytes_retrans"]
        sent = sender["data_segs_out"]
        require(sent > 0 and 0 <= n <= sent and 0 <= b <= sender["bytes_sent"], "TCP counters")
        tcp.append(dict(segments=n, bytes=b, sent=sent, per_MiB=n/49, B_per_MiB=b/49,
                        per_sent=n/sent, peer_ooo=peer["rcv_ooopack"],
                        data_gap=sent-peer["data_segs_in"], ack_tail=peer["bytes_received"]-sender["bytes_acked"]))
    return dict(metrics=metrics, tcp=tcp, noisy=[k for k, v in metrics.items() if v["outside"]],
                retransmitted=sum(r["segments"] > 0 for r in tcp))
