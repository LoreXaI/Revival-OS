"""qk-net-v1 extension. Match by observed job boundaries and member IDs, never by clock offset."""
from collections import Counter

from k6.common import canonical, digest, require
from net_guest import HOST_CLIENT
from .contract import sha, uint

GAUGES = {"MemAvailable_KiB", "Cached_KiB", "Shmem_KiB", "Dirty_KiB", "Writeback_KiB"}
COUNTERS = {"pgfault", "pgmajfault", "nr_dirtied", "nr_written"}
COUNTERS |= {"cpu_" + k for k in ("user", "nice", "system", "idle", "iowait", "irq", "softirq")}
COUNTERS |= {"eth0_" + d + k for d in ("rx","tx") for k in ("","_B","_drop","_err")}


def host_job(intent, obs):
    h = obs["nfs_host"]
    sha(h["library_sha256"])
    require(obs["nfs_clock"] == "host_monotonic_ns" and obs["nfs_protocol"] == "NFSv3 TCP host usernet"
            and h["client"] == "libnfs.so.14" and "loopback_delta_B" not in obs, "NFS host client")
    require(uint(h["read_B"]) == uint(h["write_B"]) == intent["bytes"] and h["sha256"] == intent["sha256"]
            and uint(h["pause_ms"]) == (125 if intent["nfs"] == "limited" else 0), "NFS host demand")
    require(uint(obs["nfs_submit_ns"]) <= uint(h["start_ns"]) <= uint(h["read_start_ns"])
            < uint(h["read_end_ns"]) <= uint(h["end_ns"]) <= uint(obs["nfs_join_ns"]), "NFS host clock")
    if intent["smb_read_B"]:
        get = obs["get"]
        require(obs["overlap_observed"] is True and
                max(get["start_ns"], h["read_start_ns"]) < min(get["end_ns"], h["read_end_ns"]),
                "host readers did not overlap")


def validate(plan, sample, windows):
    net = sample["guest"]["network"]
    mode = plan["network"]
    require(windows and mode in ("local","host") and sample["events"] and sample["services"]
            and plan["storage"]["geometry"] == "raid1", "expected captured RAID1 service workload")
    require(plan["clients"]["nfs"] == (HOST_CLIENT if mode == "host" else "guest local TCP v3"),
            "NFS plan")
    require(set(net) == {"version","clock","snaplen","pcap_sha256","frames","frame_count","frames_sha256"} and
            net["version"] == "qk-net-v1" and net["clock"] == "qemu_virtual_relative_us"
            and net["snaplen"] == 64, "PCAP metadata")
    sha(net["pcap_sha256"])
    frames = net["frames"]
    require(isinstance(frames, list) and frames, "missing NIC input")
    require(len(frames) == uint(net["frame_count"]) and digest(canonical(frames)) == net["frames_sha256"],
            "frame receipt")
    last = 0
    for i, f in enumerate(frames):
        require(set(f) == {"seq","t_us","length","direction","service","l2","destination","oversize"}
                and uint(f["seq"]) == i and uint(f["t_us"]) >= last and (i or not f["t_us"]),
                "frame order or fields")
        require(f["direction"] in ("rx","tx") and f["destination"] in ("unicast","broadcast","multicast")
                and f["l2"] in ("ipv4","ipv6","arp","other") and
                f["service"] in ("smb","nfs","mount","other") and
                (f["service"] == "other" or f["l2"] == "ipv4") and
                f["oversize"] is (uint(f["length"], 14, 65549) > 1514), "frame geometry")
        require(mode == "host" or f["service"] not in ("mount","nfs"), "NFS leaked onto local control NIC")
        last = f["t_us"]
    offset = tick = 0
    for row in sample["services"]:
        obs = row["observations"]
        marks = obs["nic"]
        a, b = marks["begin"], marks["end"]
        lo, hi = windows[row["phase"]]
        require(offset <= uint(a["index"]) <= uint(b["index"]) <= len(frames) and
                max(tick, lo) <= uint(a["lo_ns"]) <= uint(a["hi_ns"]) < uint(b["lo_ns"])
                <= uint(b["hi_ns"]) <= hi, "NIC job bounds")
        offset, tick = b["index"], b["hi_ns"]
        totals = Counter()
        for f in frames[a["index"]:offset]:
            totals[f["service"],f["direction"]] += f["length"]
        for key, active, end in (("smb", row["smb_read_B"], "complete"), ("nfs", row["nfs"] != "off", "join")):
            if active:
                require(a["hi_ns"] <= obs[key+"_submit_ns"] <= obs[key+"_"+end+"_ns"] <= b["lo_ns"],
                        "client outside capture")
                if key == "smb" or mode == "host":
                    require(min(totals[key,d] for d in ("tx","rx")) >= row["bytes"], "missing NIC demand")
        start, stop = marks["initial"], marks["final"]
        require(set(start) == set(stop) == GAUGES | COUNTERS, "incomplete VM observation")
        for key in start:
            v, w = uint(start[key]), uint(stop[key])
            require(key in GAUGES or key == "cpu_iowait" or v <= w, "counter regression")
        require(("recheck" in plan) == ("recheck" in obs), "unexpected hash load")
        if "recheck" in plan:
            require(mode == "host" and plan["id"] == "raid1-fast" and plan["recheck"] == "rtorrent-v1",
                    "unexpected recheck mode")
            rt = obs["recheck"]
            require(uint(rt["accepted_start"]) < uint(rt["accepted_stop"]) <= uint(rt["accepted_total"])
                    == uint(rt["hash_count"]) == 385, "rTorrent piece accounting")
            require(uint(rt["progress"], 1) == rt["accepted_stop"] - rt["accepted_start"]
                    and rt["file_B"] == 384*65536 + 16 and rt["piece_B"] == 65536
                    and rt["sha256"] == "69563a27f17069d14097c560fb8a964a26003697440c625c018c79b109fc8088"
                    and rt["rtorrent_sha256"] == "63036e153ea6d27b23ee30facbdd0e8128353ea2cbbb5e8762c1a3eab0f0b998"
                    and rt["torrent_sha256"] == "eae234f27e6a5a14e89f00cfb8f6a7ca0d84a1ff54e4dec7bb7e662393c5815f",
                    "rTorrent identity")


def correlate(sample, retired):
    """Report model latency of the same submitted cohort, irrespective of completion phase."""
    frames = sample["guest"]["network"]["frames"]
    jobs = {}
    for service in sample["services"]:
        obs = service["observations"]
        marks = obs["nic"]
        a, b = marks["begin"], marks["end"]
        window = frames[a["index"]:b["index"]]
        by_service = {}
        for f in window:
            d = f["direction"]
            data = by_service.setdefault(f["service"], dict(rx=0, tx=0, rx_B=0, tx_B=0))
            data[d] += 1
            data[d+"_B"] += f["length"]
        members = {}
        for name in sample["storage"]["members"]:
            events = [r for r in sample["events"] if r["member"] == name]
            rows = [r for r in events if a["hi_ns"] <= r["submit"] < b["lo_ns"]]
            members[name] = dict(submitted=len(rows),
                completed_in_window=sum(a["hi_ns"] <= r["complete"] < b["lo_ns"] for r in events),
                read_sectors=sum(r["sectors"] for r in rows if r["op"] == "read"),
                write_sectors=sum(r["sectors"] for r in rows if r["op"] == "write"),
                flushes=sum(r["op"] == "flush" for r in rows),
                modeled_retired=sum(r["id"] in retired for r in rows),
                modeled_max_latency_ns=max((retired[r["id"]] for r in rows), default=None))
        job = dict(frames=len(window), by_service=by_service, members=members,
                   phase=service["phase"], host_window_ns=b["lo_ns"]-a["hi_ns"],
                   counters={k: marks["final"][k]-marks["initial"][k] for k in COUNTERS},
                   gauges={k: [marks[s][k] for s in ("initial","final")] for k in GAUGES},
                   recheck=obs.get("recheck"))
        jobs[service["id"]] = job
    return dict(jobs=jobs, unassigned_frames=len(frames)-sum(r["frames"] for r in jobs.values()),
                match="job_boundaries_and_member_request_ids", per_packet_io=False, coupled=False)
