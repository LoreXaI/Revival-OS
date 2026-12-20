"""Project a verified qk-net-v1 capture onto hypothetical single-core schedules.

Use host monotonic intervals relative to the boot mark for storage and jobs.
Place each whole observed NIC burst inside its own job, preserving all PCAP
deltas within that job. Alignment is a sensitivity parameter. No cross-clock
offset, request-to-frame mapping or physical calibration is inferred.
"""
if __package__:
    from . import bridge
else:
    import bridge

from k6.common import require
from receipts import receipts


def _shifts(window, job):
    """Sweep integer shifts with enough possible TCP payload during every read.

    For a TX at t in the earliest whole burst, [read_start-t, read_end-t)
    contains exactly the translations that place it inside that read. Count
    at most length - (14 Ethernet + 20 IPv4 + 20 TCP) per packet. Options,
    retransmissions, padding and application headers make this optimistic.
    Passing is necessary, never sufficient to establish packet attribution.
    """
    begin, end = job["begin_ns"], job["end_ns"]
    reads = {}
    if job["smb_B"]:
        reads["smb"] = (job["get_start_ns"], job["get_end_ns"], job["smb_B"])
    if job["nfs_host_B"]:
        reads["nfs"] = (job["nfs_start_ns"], job["nfs_end_ns"], job["nfs_host_B"])
    base = window[0]["t_us"]
    limit = end - begin - (window[-1]["t_us"] - base) * 1000
    require(limit > 0, "PCAP burst exceeds internal job interval")
    changes = {0: [], limit: []}
    for row in window:
        service = row["service"]
        if row["direction"] != "tx" or service not in reads:
            continue
        start, stop, _ = reads[service]
        t = begin + (row["t_us"] - base) * 1000
        lo, hi = max(0, start - t), min(limit, stop - t)
        capacity = max(0, row["length"] - 54)
        if lo < hi and capacity:
            changes.setdefault(lo, []).append((service, capacity))
            changes.setdefault(hi, []).append((service, -capacity))
    valid = []
    active = dict.fromkeys(reads, 0)
    previous = 0
    for at in sorted(changes):
        if previous < at and all(active[s] >= reads[s][2] for s in reads):
            if valid and valid[-1][1] == previous:
                valid[-1] = (valid[-1][0], at)
            else:
                valid.append((previous, at))
        for service, delta in changes[at]:
            active[service] += delta
        previous = at
    require(valid, "no common burst alignment for host reads")
    return limit, valid


def _place(window, job, alignment, frames):
    """Select the first, lower median or last admissible ns, skipping gaps."""
    if not window:
        require(not job["smb_B"] and not job["nfs_host_B"], "empty host trace")
        return dict(unconstrained=0, admissible=0, ranges=0, shift_ns=None)
    limit, valid = _shifts(window, job)
    count = sum(hi - lo for lo, hi in valid)
    rank = {"early": 0, "center": (count - 1) // 2, "late": count - 1}[alignment]
    for lo, hi in valid:
        if rank < hi - lo:
            shift = lo + rank
            break
        rank -= hi - lo
    start = job["begin_ns"] + shift
    base = window[0]["t_us"]
    for row in window:
        frames.append(dict(seq=len(frames), t_ns=start + (row["t_us"] - base) * 1000,
                           direction=row["direction"], length=row["length"], service=row["service"]))
    return dict(unconstrained=limit, admissible=count, ranges=len(valid), shift_ns=shift)


def _job(row, origin, mode):
    """SMB work is the GET alone, including its short tail, never PUT or NFS."""
    obs = row["observations"]
    marks = obs["nic"]
    begin = marks["begin"]["hi_ns"] - origin
    end = marks["end"]["lo_ns"] - origin
    sizes = []
    first = last = None
    smb = 0
    if row["smb_read_B"] is not None:
        get = obs["get"]
        first, last = get["start_ns"] - origin, get["end_ns"] - origin
        require(begin <= first < last <= end, "empty or unbounded GET")
        smb = row["bytes"]
        sizes = [*get["chunks_B"], get["short_response_B"]]
        require(all(type(n) is int and n > 0 for n in sizes) and sum(sizes) == smb,
                "SMB read size balance")
    nfs_B = 0
    nfs_first = nfs_last = None
    if mode == "host" and row["nfs"] != "off":
        nfs = obs["nfs_host"]
        nfs_first = nfs["read_start_ns"] - origin
        nfs_last = nfs["read_end_ns"] - origin
        nfs_B = row["bytes"]
    rt = obs.get("recheck")
    if rt:
        require(first is not None and type(rt["file_B"]) is int, "recheck requires GET")
    return dict(id=row["id"], phase=row["phase"], begin_ns=begin, end_ns=end,
                smb_B=smb, get_start_ns=first, get_end_ns=last, read_sizes_B=sizes,
                nfs_host_B=nfs_B, nfs_start_ns=nfs_first, nfs_end_ns=nfs_last,
                recheck_B=rt["file_B"] if rt else 0, recheck_start_ns=first if rt else None,
                source_begin=marks["begin"]["index"], source_end=marks["end"]["index"])


def project(packet, alignment):
    """Return a fresh JSON-ready projection. No raw clock epochs or user metadata."""
    require(alignment in ("early", "center", "late"), "unknown burst alignment")
    bridge.validate(packet)
    plan = packet["scenario"]
    require("network" in plan, "expected qk-net-v1 input")
    sample = packet["guest"]
    origin = sample["guest"]["phase_windows"]["boot"][0]
    net = sample["guest"]["network"]
    source = net["frames"]
    frames, jobs = [], []
    cursor = excluded = excluded_B = 0
    for row in sample["services"]:
        require(row["id"] in ("pre", "post", "smb", "nfs", "limit", "free"),
                "unknown QK-01 service job")
        job = _job(row, origin, plan["network"])
        left, right = job["source_begin"], job["source_end"]
        excluded += left - cursor
        excluded_B += sum(f["length"] for f in source[cursor:left])
        cursor = right
        job["frame_begin"] = len(frames)
        job["placement"] = _place(source[left:right], job, alignment, frames)
        job["frame_end"] = len(frames)
        jobs.append(job)
    excluded += len(source) - cursor
    excluded_B += sum(f["length"] for f in source[cursor:])
    captured_B = sum(f["length"] for f in source)
    require(len(frames) + excluded == len(source) and
            sum(f["length"] for f in frames) + excluded_B == captured_B, "NIC balance")

    # Preserve the complete post-MD stream, including operations outside jobs,
    # overlapping check traffic, barriers and completions beyond job boundaries.
    events = [dict(e, submit=e["submit"] - origin, complete=e["complete"] - origin)
              for e in sample["events"]]
    require(receipts(events) == sample["storage"]["receipts"], "member command balance")
    provenance = dict(source_kind="emulated", source_schema=net["version"],
                      acquisition_sha=packet["run"]["acquisition_sha"],
                      frames_sha256=net["frames_sha256"], nfs_mode=plan["network"],
                      origin="host_monotonic_boot", cross_clock_subtraction=False,
                      nic_placement="joint_tcp_capacity_whole_job_preserved_deltas",
                      tcp_minimum_l2_l3_l4_B=54, recheck_anchor="synthetic_get_start",
                      calibration=False, feedback=False)
    return dict(schema="qk-core-input-v1", input_sha256=packet["digest"], alignment=alignment,
                fit_allowed=False, provenance=provenance, jobs=jobs, frames=frames, events=events,
                members=list(sample["storage"]["members"]), excluded_frames=excluded,
                excluded_B=excluded_B, captured_frames=len(source), captured_B=captured_B)
