# SPDX-License-Identifier: GPL-3.0-or-later
"""One complete READ per scheduled GET. Compare launches on the client clock."""
from collections import Counter
import csv
import re
import sys

import exchange as e
import site_records
from exchange import require, read, sha

sys.path.insert(0, str(e.HERE.parent/"memory-8m"))
CAP = 120 * 1024
DIGEST = sha(bytes(CAP))
SEC = 10**9


def actions(program, start, gets):
    step = program["interval_s"]
    offsets = list(range(2, 60, step))
    require(step in (2,4) and len(gets) == len(offsets), "pace geometry")
    previous = start
    submits, lags = [], []
    for i, (offset, g) in enumerate(zip(offsets, gets), 1):
        planned = start + offset*SEC
        sent = g["sent_ns"]
        submit = g["first_submit_ns"]
        recv = g["first_recv_ns"]
        require(g["slot"] == i and g["planned_ns"] == planned and planned <= sent <= g["flushed_ns"]
                <= planned + SEC//4 and g["lateness_ns"] == sent - planned and previous <= planned
                and sent <= g["pull_begin_ns"] <= submit <= g["first_submitted_ns"] <= recv
                <= g["first_sink_ns"] <= g["last_sink_ns"] <= g["pull_end_ns"] <= g["verified_ns"]
                <= start + 60*SEC and g["first_read_ns"] == recv-sent and g["submit_to_recv_ns"] == recv-submit
                and g["max_contiguous_gap_ns"] == g["first_sink_ns"]-sent, "submission chronology")
        require(g["local_bytes"] == CAP and g["digest_match"] and g["sha256"] == DIGEST
                and g["read_lengths"] == {str(CAP):1}, "single GET bytes")
        submits.append(submit-start)
        lags.append(submit-planned)
        previous = g["verified_ns"]
    gaps = [b-a for a,b in zip(submits,submits[1:])]
    return dict(submit_offset_ns=submits, submit_lag_ns=lags, submit_intervals_ns=gaps,
                min_interval_ns=min(gaps), max_interval_ns=max(gaps),
                read_response_ns=[g["submit_to_recv_ns"] for g in gets],
                command_to_first_read_ns=[g["first_read_ns"] for g in gets])


def differences(a,b):
    require(a["pair_id"] == b["pair_id"] and
            {a["provider_requested"],b["provider_requested"]} == {"software","afalg"}, "pace pair")
    sw, hw = (a,b) if a["provider_requested"] == "software" else (b,a)
    def delta(name):
        return [y-x for x,y in zip(sw["cadence"][name], hw["cadence"][name], strict=True)]
    lag, gap = delta("submit_lag_ns"), delta("submit_intervals_ns")
    return dict(delta="afalg_minus_software", submit_lag_ns=lag, interval_ns=gap,
                max_abs_lag_difference_ns=max(map(abs,lag)), max_abs_interval_difference_ns=max(map(abs,gap)))


def one_read(action, trace):
    get = e.take(action, "slot planned_ns sent_ns flushed_ns lateness_ns pull_begin_ns pull_end_ns "
                 "first_submit_ns first_submitted_ns first_recv_ns first_sink_ns last_sink_ns verified_ns "
                 "submit_to_recv_ns first_read_ns max_contiguous_gap_ns local_bytes")
    require(action["decision"] == "submit" and action["sha256"] == DIGEST and action["digest_match"] is True
            and action["read_lengths"] == {str(CAP):1} and action["max_read_gap_ns"] is None, "GET proof")
    with trace.open() as f:
        rows = list(csv.DictReader(f))
    require([x["event"] for x in rows if x["event"] != "eligible"] == ["begin","submit","recv","sink","end"]
            and all(int(x["status"]) == 0 for x in rows), "one response")
    begin, submit, recv, sink, stop = [x for x in rows if x["event"] != "eligible"]
    require(all(int(x["length"]) == CAP and int(x["offset"]) == 0 for x in (begin,submit,recv,sink,stop))
            and all(int(x["result"]) == CAP for x in (recv,sink,stop))
            and all(int(x["max_read"]) == CAP and int(x["cipher_id"]) == 1 for x in (submit,recv))
            and submit["seq"] == recv["seq"] and int(stop["file_bytes"]) == CAP, "READ shape")
    for event, field, key in [(begin,"start_ns","pull_begin_ns"), (submit,"start_ns","first_submit_ns"),
                             (submit,"end_ns","first_submitted_ns"), (recv,"end_ns","first_recv_ns"),
                             (sink,"end_ns","first_sink_ns"), (sink,"end_ns","last_sink_ns"),
                             (stop,"end_ns","pull_end_ns")]:
        require(int(event[field]) == get[key], "READ timestamp")
    return dict(get, digest_match=True, sha256=DIGEST, read_lengths={str(CAP):1})


def worker(case, phase, attempt):
    import reduce_b1 as b1
    a,b = b1.stream(case/"worker-points.private.jsonl")
    require(a == phase["worker_before"] and b == phase["worker_after"]
            and a["label"] == "window_start" and b["label"] == "window_end", "worker endpoints")
    segment = dict(b1.b1.delta(a,b), through="window_end")
    require([segment] == b1.stream(case/"segments.jsonl"), "worker segment")
    close = e.take(read(case/"close.json"), "first_ns last_ns")
    require(b["reply_ns"] <= close["first_ns"] <= close["last_ns"], "close")
    reported = phase["worker"]
    require(reported == attempt["worker"] and reported["minor_faults"] == segment["minflt"]
            and reported["major_faults"] == segment["majflt"], "worker faults")
    return dict(worker_continuous=True, sample_after_get=False, points=[b1.public_point(x) for x in (a,b)],
                page_bytes=attempt["page_bytes"], minor=segment["minflt"], major=segment["majflt"],
                segments=[segment], close=close)


def plan(batch):
    _, spacing, profile, pairs, _ = batch.split("-")
    step = int(spacing[0])
    return [dict(interval_s=step, provider=arm, replica=i, site_probe=profile=="sites",
                 get_offsets_s=list(range(2,60,step)))
            for i in range(1, int(pairs[0])+1) for arm in
            (("software","afalg") if i%2 else ("afalg","software"))]


def verify(rows, batch):
    expected = plan(batch)
    require(0 < len(rows) <= len(expected) and (len(rows)==len(expected) or rows[-1]["status"]=="interrupted"),
            "pace plan coverage")
    for i, (row, p) in enumerate(zip(rows, expected),1):
        arm, n = p["provider"], len(p["get_offsets_s"])
        require(row["pair_id"] == f"{batch}-{p['replica']}" and row["provider_requested"] == arm, "pace order")
        if row["status"] == "interrupted":
            require(i == len(rows) and row["planned_windows"] == len(expected), "pace stopped")
            break
        require(row["status"] == "success" and row["integrity"] is True and row["smb_bytes"] ==
                row["smb_verified_bytes"] == n*CAP and row["read_actual_bytes"] == row["read_max_bytes"]
                == row["negotiated_read_bytes"] == CAP and row["max_read_gap_ns"] is None
                and row["smb_max_pause_ns"] == max(x["max_contiguous_gap_ns"] for x in row["gets"])
                and row["nfs_offer_Bps"] == 8*e.MIB and row["useful_ns"] == 60*SEC
                and row["worker"]["sample_after_get"] is False, "pace geometry")
        require(row["provider"] == ("nettle_by_verified_process_configuration" if arm=="software" else
                "cesa_for_observed_full_size") and row["cesa_ops"] == (n if arm=="afalg" else 0)
                and row["fallback_ops"] == 0, "pace provider")
        require(actions(p,row["start_ns"],row["gets"]) == row["cadence"], "cadence")
        if i%2 == 0:
            require(differences(rows[i-2],row) == row["pair_differences"], "paired cadence")
        require(("site_records" in row) == p["site_probe"], "site probe")
        if p["site_probe"]:
            site_records.verify(row, [CAP+80]*n)



def convert(folder, batch):
    import reduce_b1 as b1
    program = read(folder/"pace-program.json")
    require(folder.name.startswith(batch[:-2]) and read(folder/"cleanup.json")["verified"]
            and not (folder/"scope.private.json").exists(), "pace not closed")
    hashes = {"runner":program["runner_sha256"], "worker_runner":program["b1_sha256"],
              "program":sha((folder/"pace-program.json").read_bytes())}
    expected = plan(batch)
    if expected[0]["site_probe"]:
        hashes["site_probe"] = program["probe_sha256"]
        require(hashes["site_probe"]==site_records.PROBE,"unknown site observer")
    require(read(folder/"run.json")["plan"] == program["plan"] and len(program["plan"]) == len(expected)
            and all(all(x[k] == v for k,v in p.items()) and x["get_bytes"]==x["cap"]==CAP and x["offer"]==8
                    and x["seconds"]==60 and x["sample_after_get"] is False
                    for p,x in zip(expected,program["plan"])), "unknown pace plan")
    rows, tcp = [], []
    for i, case in enumerate(sorted(folder.glob("case-*")), 1):
        p = expected[i-1]
        arm = p["provider"]
        n = len(p["get_offsets_s"])
        require(case.name == f"case-{i:02d}", "case ordinal")
        ids = dict(session_id=batch,run_id=f"r{i}",window_id="w1")
        keys = dict(pair_id=f"{batch}-{p['replica']}",provider_requested=arm)
        attempt = read(case/"attempt.json")
        if attempt["status"]=="interrupted" or (case/"cadence-failure.json").exists():
            path = "cadence-failure.json" if (case/"cadence-failure.json").exists() else "attempt.json"
            rows.append(e.interrupted(case, dict(ids,**keys), len(expected), path))
            continue
        row, phase = e.observed(case, ids)
        settings = read(case/"case.json")
        require(settings["kernel_notes_sha256"] == e.KERNEL and settings["sequence"] == i
                and settings["program"] == program["plan"][i-1] and settings["provider_arm"] == arm
                and settings["rx_usec"] == 250 and settings["tx_usec"] == 0
                and attempt["eligible"] and phase["schedule_met"] and attempt["validated_tree_before_and_after"]
                and phase["nfs"]["verified"] and attempt["nfs_verified_bytes"] == row["nfs_bytes"]
                == phase["nfs"]["delivered_bytes"], "pace run")
        schedule = b1.stream(case/"schedule.jsonl")
        gets = [one_read(g, case/f"get-{j:02d}.csv") for j,g in enumerate(schedule,1)]
        cadence = actions(p,row["start_ns"],gets)
        require(cadence == read(case/"cadence.json"), "cadence receipt")
        trace = (case/"trace.txt").read_bytes()
        events = Counter()
        for line in trace.splitlines():
            require(re.fullmatch(rb"[a-z-]+ [0-9]{1,10}",line), "trace grammar")
            name, size = line.decode().split()
            if int(size)>=16384 or name in ("missing-driver","auth-rejected"):
                events[name,int(size)] += 1
        require((arm=="software" and not trace) or
                (arm=="afalg" and events==Counter({("encrypt",CAP+80):n})), "trace count")


        provider = read(case/"provider.json")["provider_actual"]
        row.update(**keys, status="success", smb_verified_bytes=attempt["verified_bytes"], integrity=True,
                   nfs_offer_Bps=8*e.MIB, read_max_bytes=CAP, read_actual_bytes=CAP,
                   negotiated_read_bytes=read(case/"negotiate.json")["negotiated_read_write_trans"][0],
                   worker=worker(case, phase, attempt), worker_cpu_ns=attempt["worker"]["worker_cpu_ns"],
                   gets=gets, cadence=cadence, first_read_ns=gets[0]["first_read_ns"],
                   smb_max_pause_ns=max(x["max_contiguous_gap_ns"] for x in gets),
                   provider=provider, provider_evidence="worker_and_trace" if arm=="afalg" else "worker_configuration",
                   cesa_ops=n if arm=="afalg" else 0, fallback_ops=0)
        if arm=="afalg":
            row["tx_message_bytes_histogram"] = {str(CAP+80):n}
        row.setdefault("missing_reason",{})["max_read_gap_ns"] = "one_read_per_get"
        if p["site_probe"]:
            import sites
            calls = sites.parse_site((case/"sites.csv").read_bytes(),n)
            require(calls == read(case/"sites.json"), "site receipt")
            hashes[f"r{i}-sites"] = sha((case/"sites.csv").read_bytes())
            row.update(site_records.reduced(calls))
        if i%2==0:
            row["pair_differences"] = differences(rows[-1],row)
            require(row["pair_differences"] == read(folder/f"pair-{i//2:02d}.json"), "pair receipt")
        rows.append(e.complete(row))
        tcp.extend(e.flows(case,ids))
        for file in ("trace.txt", "schedule.jsonl", "read-timeline.csv", "phases.jsonl", "attempt.json",
                     "telemetry-1.json", "tcp-1.json", "events.jsonl", "worker-points.private.jsonl"):
            hashes[f"r{i}-"+file.split(".")[0]] = sha((case/file).read_bytes())
    verify(rows, batch)
    return rows, hashes, tcp


def report(rows):
    from statistics import median

    def span(values):
        return [min(values),median(values),max(values)]

    result = []
    for row in rows:
        case = {k:row[k] for k in ("run_id","pair_id","status","provider_requested")}
        result.append(case)
        if row["status"] == "interrupted":
            continue
        case.update({k:row[k] for k in ("smb_bytes","nfs_bytes","worker_cpu_ns","cesa_ops")})
        case.update({k:row["worker"][k] for k in ("minor","major")})
        case.update({k:span(row["cadence"][k]) for k in ("submit_intervals_ns","submit_lag_ns",
                     "read_response_ns","command_to_first_read_ns")})
        if "pair_differences" in row:
            case["absolute_paired_difference"] = {k:span(list(map(abs,row["pair_differences"][k])))
                                                  for k in ("interval_ns","submit_lag_ns")}
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=e.PACE)
    args = parser.parse_args()
    print(e.encode(report(e.validate(e.HERE/"sim06"/args.batch))).decode(), end="")
