# SPDX-License-Identifier: GPL-3.0-or-later
"""Only timed P2 observations with the client trace and process sampler enabled."""
import csv
from collections import Counter
import json


def require(condition):
    if not condition:
        raise ValueError("P2 observer coverage")


def summarize(records):
    matches = user = system = minor = major = 0
    peak = 0
    previous = {}
    last = -1
    for sample in records:
        require(last < sample["begin_ns"] <= sample["end_ns"])
        current = {}
        for task in sample["children"]:
            i = task["ordinal"]
            require(i not in current and all(type(v) is int and v >= 0 for v in task.values()))
            current[i] = task
            peak = max(peak, task["VmRSS"])
            if i in previous:
                deltas = [task[k]-previous[i][k] for k in ("ut", "st", "minflt", "majflt")]
                require(min(deltas) >= 0)
                matches += 1
                user += deltas[0]
                system += deltas[1]
                minor += deltas[2]
                major += deltas[3]
        previous, last = current, sample["end_ns"]
    require(matches > 0)
    return dict(clock="nas-monotonic", coverage="adjacent_only", samples=len(records),
                records=records, child_matches=matches, clk_tck=100,
                child_user_ns=user*10**7, child_system_ns=system*10**7,
                child_minor_faults=minor, child_major_faults=major,
                child_max_observed_rss_kib=peak)


def children(case):
    info = json.loads((case/"worker-sampler.json").read_bytes())
    require(info["exit_code"] == 0)
    master, ordinals, records = None, {}, []
    fields = ("ut", "st", "minflt", "majflt", "threads", "VmRSS", "VmHWM")
    for line in (case/"workers.jsonl").read_bytes().splitlines():
        p = json.loads(line)
        require(p["hz"] == 100 and p["sample"] == len(records))
        children = []
        identity = None
        for g in p["groups"]:
            if not g["stable"]:
                continue
            key = g["pid"], g["start"]

            if g["pid"] == p["master"]:
                identity = key
            elif g["ppid"] == p["master"]:
                ordinal = ordinals.setdefault(key, len(ordinals)+1)
                children.append(dict({k:g[k] for k in fields}, ordinal=ordinal))
        master = master or identity
        require(master is not None and master == identity)
        records.append(dict(begin_ns=p["begin_ns"], end_ns=p["end_ns"], children=children,
                            unstable=sum(not g["stable"] for g in p["groups"])))
    return summarize(records)


def read_stats(events, start_ns):
    requests = {}
    received = []
    ordered = {}
    pending = set()
    sink = contiguous = unordered = 0
    for event, time, seq, offset, length, result in events:
        if event == "submit":
            require(seq > 0 and seq not in requests and 0 < length <= 8388608)
            requests[seq] = (offset, length)
            pending.add(seq)
        elif event == "recv":
            require(seq in pending and requests[seq] == (offset, length) and result == length)
            pending.remove(seq)
            received.append(time)
            unordered += offset != contiguous
            require(offset not in ordered and offset >= contiguous)
            ordered[offset] = result
            while contiguous in ordered:
                contiguous += ordered.pop(contiguous)
        elif event == "sink":
            require(offset == sink and result == length)
            sink += result
        else:
            raise ValueError("unexpected client event")
    require(sink <= contiguous)
    return dict(first_read_ns=received[0]-start_ns if received else None,
                max_read_gap_ns=max((b-a for a,b in zip(received, received[1:])),default=None),
                read_actual_bytes=max((n for _, n in requests.values()),default=None),
                read_completions=len(received), pending_requests=len(pending),
                completed_bytes=contiguous+sum(ordered.values()), contiguous_bytes=contiguous,
                sink_bytes=sink, out_of_order_count=unordered,
                read_lengths=dict(Counter(str(requests[k][1]) for k in requests if k not in pending)))


def reads(case, row):
    events = []
    end = row["start_ns"] + row["useful_ns"]
    last = row["start_ns"]
    with (case/"read-timeline.csv").open() as fo:
        for record in csv.DictReader(fo):
            now = int(record["end_ns"])
            if now > end:
                break
            require(last <= now)
            last = now
            kind = record["event"]
            if kind not in ("submit", "recv", "sink"):
                continue
            require(int(record["status"]) == 0)
            if kind == "submit":
                require(int(record["cipher_id"]) == 1 and int(record["max_read"]) == 8388608)
            events.append([kind, now] + [int(record[k]) for k in ("seq", "offset", "length", "result")])
    result = read_stats(events, row["start_ns"])
    summary = json.loads((case/"read-summary.json").read_bytes())
    require(result["read_lengths"] == summary["actual_completed_lengths"]
            and summary["negotiated_read_bytes"] == 8388608 and summary["ccm_cipher"])
    return dict(result, read_events=events)


def report(row):
    """Client cut-off versus sampling, and adjacent child counters on the NAS."""
    start = row["start_ns"]
    first = start
    sink = []
    peak = inflight = 0
    for kind, t, _, _, length, _ in row["read_events"]:
        require(first <= t <= start + row["useful_ns"])
        first = t
        if kind == "sink":
            sink.append(t-start)
        else:
            inflight += length if kind=="submit" else -length
            require(inflight >= 0)
            peak = max(peak,inflight)
    records = row["child_group"]["records"]
    sums = {}
    previous = {}
    for point in records:
        tasks = {child["ordinal"]:child for child in point["children"]}
        for k, task in tasks.items():
            total = sums.setdefault(k, dict(points=0, intervals=0, minor=0, major=0, ticks=0,
                                             peak_rss_kib=0, max_reported_hwm_kib=0))
            total["points"] += 1
            total["peak_rss_kib"] = max(total["peak_rss_kib"],task["VmRSS"])
            total["max_reported_hwm_kib"] = max(total["max_reported_hwm_kib"],task["VmHWM"])
            if k in previous:
                total["intervals"] += 1
                for field, column in [("minflt","minor"),("majflt","major"),("ut","ticks"),("st","ticks")]:
                    total[column] += task[field]-previous[k][field]
        previous = tasks
    group = row["child_group"]
    require(sum(s["ticks"] for s in sums.values())*10**7==group["child_user_ns"]+group["child_system_ns"]
            and sum(s["minor"] for s in sums.values())==group["child_minor_faults"]
            and sum(s["major"] for s in sums.values())==group["child_major_faults"])
    return dict(tx_profile=row["tx_profile"], children=sums,
                child_span_ns=records[-1]["end_ns"]-records[0]["begin_ns"], peak_outstanding_bytes=peak,
                first_sink_ns=sink[0] if sink else None, last_sink_ns=sink[-1] if sink else None,
                sink_minus_sampled_bytes=row["sink_bytes"]-row["smb_bytes"])


if __name__ == "__main__":
    import exchange as e
    for row in e.validate(e.HERE/"sim06"/e.OBSERVED):
        print(e.encode(report(row) if row["status"]=="success" else {"status":row["status"]}).decode(),end="")
