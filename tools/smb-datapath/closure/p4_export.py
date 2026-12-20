# SPDX-License-Identifier: GPL-3.0-or-later
"""P4 functional evidence only. Reconcile two implementations, not throughput pairs."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re

import plan
import reduce as r
from reduce import x, require, read, encode, sha

EPISODES = {"both":(48,49), "mixed":(48,1), "cut":(49,48), "reconnect":(0,48)}
PROFILES = {"closure-p4-"+extra+arm.lower():arm for arm in "OSC" for extra in ("", "samba-")}


def python_events(events, cap, length, cut):
    require([e["event"] for e in events[:2]] == ["start","profile"] and events[0]["version"] == "1.17.0",
            "Python implementation")
    profile = events[1]
    require(profile["compatible"] and profile["read_max_bytes"] == cap and profile["dialect"] == 785
            and profile["cipher_id"] == 1 and profile["signing_algorithm_id"] in (None,1)
            and profile["encrypted"] and profile["client_requires_signing"]
            and profile["server_requires_signing"], "Python protection")
    require(all(a["ns"] <= b["ns"] for a,b in zip(events,events[1:])), "Python events")
    position = pending = 0
    submits, replies = Counter(), Counter()
    for e in (events[2:] if cut else events[2:-1]):
        require(e["offset"] == position and 0 < e["length"] <= cap, "Python READ")
        if e["event"] == "submit":
            require(pending == 0, "Python submit")
            pending = e["length"]
            submits[str(pending)] += 1
        else:
            require(e["event"] == "recv" and e["length"] <= pending, "Python receive")
            position += e["length"]
            replies[str(e["length"])] += 1
            pending = 0
    if cut:
        require(0 < position < length and pending > 0, "Python cancellation")
    else:
        require(events[-1]["event"] == "complete" and events[-1]["verified"] and not pending
                and events[-1]["size"] == position == length, "Python digest")
    return dict(requests=dict(submits), replies=dict(replies), bytes=position,
                pending=pending, verified=not cut, first_submit_ns=events[2]["ns"],
                last_event_ns=events[-1]["ns"], negotiated_read_bytes=cap, ccm=True)


def samba_events(records, cap, length, cut_seq=None):
    require(records[0]["event"] == "begin" and int(records[0]["length"]) == length
            and ((records[-1]["event"] == "end" and int(records[-1]["status"]) == 0)
                 if cut_seq is None else records[-1]["event"] != "end"), "Samba incomplete")
    sent, received, sink, pending = Counter(), Counter(), [], {}
    offset = written = 0
    for row in records:
        kind = row["event"]
        if kind not in ("submit", "recv", "sink"):
            continue
        seq, pos, size, got, t = (int(row[k]) for k in ("seq", "offset", "length", "result", "end_ns"))
        require(int(row["status"]) == 0, "Samba error")
        if kind == "submit":
            require(int(row["max_read"]) == cap and int(row["cipher_id"]) == 1 and seq not in pending
                    and pos == offset and 0 < size <= cap, "Samba request")
            if not offset:
                first = t
            offset += size
            pending[seq] = (pos, size)
            sent[str(size)] += 1
        elif kind == "recv":
            require(pending.pop(seq) == (pos, size) and size == got, "Samba response")
            received[str(got)] += 1
        else:
            require(pos == written and got == size and int(row["file_bytes"]) == pos+got, "Samba sink")
            written += size
            sink.append((t, written))
    if cut_seq is not None:
        require(cut_seq in pending and 0 < written < length and offset <= length, "Samba pending")
        t = next(int(e["end_ns"]) for e in records if e["event"] == "submit" and int(e["seq"])==cut_seq)
        return dict(requests=dict(sent), replies=dict(received), bytes=written, first_submit_ns=first,
                    pending=len(pending), pending_submit_ns=t, negotiated_read_bytes=cap, ccm=True), sink
    require(sent and sent == received and not pending and offset == written == length, "Samba geometry")
    return dict(requests=dict(sent), replies=dict(received), bytes=length, first_submit_ns=first,
                last_write_ns=sink[-1][0], negotiated_read_bytes=cap, ccm=True), sink


def check_episode(folder, receipt, cap, label, fallback):
    sa_mib, other_mib = EPISODES[label]
    require(receipt["label"] == label, "episode order")
    if fallback:
        key, clock = "second", "second"
        with (folder/"second.csv").open() as fo:
            client, _ = samba_events(list(csv.DictReader(fo)),cap,other_mib*plan.MIB,
                                     receipt["pending_seq"] if label=="cut" else None)
        client.update(verified=label!="cut")
        last = client["pending_submit_ns"] if label=="cut" else client["last_write_ns"]
    else:
        key, clock = "python", "py"
        client = python_events([x.decode(s) for s in (folder/"python.jsonl").read_bytes().splitlines()],
                               cap,other_mib*plan.MIB,label=="cut")
        last = client["last_event_ns"]
    keys = ("bytes","verified","requests") + (("pending",) if "pending" in client else ())
    require(all(client[k] == receipt[key][k] for k in keys),"second client receipt")
    clocks = x.take(receipt, f"begin_ns end_ns {clock}_begin_ns {clock}_end_ns")
    reap = clocks[clock+"_end_ns"]
    require(clocks["begin_ns"] <= clocks[clock+"_begin_ns"] <= client["first_submit_ns"] <= last
            <= reap <= clocks["end_ns"], "client clocks")
    result = {key:client, "clocks":clocks}
    if sa_mib:
        clocks.update(x.take(receipt,"sa_end_ns"))
        with (folder/"read-timeline.csv").open() as fo:
            sa, sink = samba_events(list(csv.DictReader(fo)),cap,sa_mib*plan.MIB)
        require(receipt["samba"]["verified"] is True and all(receipt["samba"][k] == sa[k]
                for k in ("bytes","requests","first_submit_ns","last_write_ns")), "Samba receipt")
        require(clocks["begin_ns"] <= sa["first_submit_ns"] <= sa["last_write_ns"] <= clocks["sa_end_ns"]
                <= clocks["end_ns"] and sa["first_submit_ns"] < last
                and client["first_submit_ns"] < sa["last_write_ns"], "overlap")
        result["samba"] = dict(sa, verified=True)
        if label == "cut":
            cancelled = x.take(receipt, "pending_submit_ns signal_ns signal_sent_ns sa_bytes_at_signal")
            require(last == cancelled["pending_submit_ns"] <= cancelled["signal_ns"]
                    <= cancelled["signal_sent_ns"] <= reap < sa["last_write_ns"]
                    and 0 < cancelled["sa_bytes_at_signal"] < sa["bytes"], "cancellation timing")
            prior = max((n for t,n in sink if t<=reap), default=0)
            result["cancellation"] = dict(cancelled, survivor_sink_bytes_after_reap=sa["bytes"]-prior)
    return result


def group_snapshots(case, arm):
    points = []
    fields = "begin_ns end_ns trees ccm cmac tasks rss_kib max_task_kib fds workers workers_tx_dso"
    if (case/"group.jsonl").exists():
        for raw in (case/"group.jsonl").read_bytes().splitlines():
            point = x.decode(raw)
            marker = point["marker"]
            require(marker == "baseline" or re.fullmatch("(both|mixed|cut|reconnect)-(idle|active)", marker),
                    "group marker")
            v = x.take(point,fields)
            ok = (v["trees"] == v["workers"] == v["ccm"] == v["cmac"]
                  and v["workers_tx_dso"] == (v["workers"] if arm=="S" else 0))
            points.append(dict(v, marker=marker, profile_ok=ok))
    return points


def row_for(batch, index, label, arm):
    kib, provider, tx = plan.CONFIGURATIONS[arm]
    return dict(session_id=batch,run_id="r1",window_id=f"w{index}",pair_id=f"{batch}-{label}",
                stage=label, arm=arm, read_max_bytes=kib*1024, provider_requested=provider,
                tx_profile=tx, provider_evidence="separate_diagnostic")


def collect(case, batch, arm, attempt):
    require(attempt["status"] in ("interrupted","observed"), "attempt status")
    episodes = attempt["episodes"]
    groups = group_snapshots(case, arm)
    rows = []
    require(len(episodes) <= len(EPISODES), "extra episodes")
    prior = attempt["start_ns"]
    for i, receipt in enumerate(episodes,1):
        label = list(EPISODES)[i-1]
        folder = case/label
        require(read(folder/"receipt.json") == receipt, "receipt mismatch")
        row = row_for(batch,i,label,arm)
        cap = row["read_max_bytes"]
        info = check_episode(folder,receipt,cap,label,"-samba-" in batch)
        start, end = receipt["begin_ns"], receipt["end_ns"]
        require(prior <= start < end <= attempt["end_ns"], "episode timing")
        prior = end
        clients = [info[k] for k in ("samba","python","second") if k in info]
        useful = sum(c["bytes"] for c in clients if c["verified"])
        row.update(status="success", smb_verified_bytes=useful, smb_bytes=useful, integrity=True,
                   negotiated_read_bytes=cap, read_actual_bytes=max(int(k) for c in clients for k in c["requests"]),
                   start_ns=start, end_ns=end, nfs_bytes=0, nfs_offer_Bps=0, p4=info)
        rows.append(x.complete(row))
    if attempt["status"] == "interrupted":
        stage = attempt.get("stage","setup")
        require(stage in (*EPISODES,"setup"),"interrupted stage")
        row = row_for(batch,len(rows)+1,stage,arm)
        exc = attempt.get("exception")
        if exc not in ("ValueError","RuntimeError","OSError","TimeoutError","TimeoutExpired","KeyboardInterrupt",
                       "CalledProcessError","BrokenPipeError","AssertionError"):
            exc = "other"
        row.update(status="interrupted",stop_reason="case_incomplete",exception_class=exc,
                   smb_verified_bytes=None,smb_bytes=None,integrity=None,
                   attempt_end_ns=attempt["end_ns"], missing_reason={k:"interrupted" for k in
                           ("smb_verified_bytes","smb_bytes","integrity")})
        rows.append(x.complete(row))
    else:
        require(len(rows) == 4 and groups and groups[0]["marker"]=="baseline"
                and groups[0]["trees"]==0 and all(p["profile_ok"] for p in groups), "P4 scope")
        for label in EPISODES:
            require(any(p["marker"]==label+"-idle" and p["trees"]==0 and p["tasks"]<=groups[0]["tasks"]
                        for p in groups), "idle recovery")
            if label in ("both","cut"):
                require(any(p["marker"]==label+"-active" and p["trees"]==2 for p in groups),"two clients")
    rows[0]["group_snapshots"] = groups
    return rows


def export(batch, source, folder):
    arm = PROFILES[batch]
    require(read(source/"cleanup.json")["verified"] is True and not (source/"scope.private.json").exists(), "batch open")
    proof = read(source/"close-provenance.json")
    require(proof["proofs"] == r.PROOFS and proof["sha256"]["tx-buffers.arm.so"] == r.COPY["tx"], "proof linkage")
    p4 = read(source/"p4-provenance.json")
    fallback = "-samba-" in batch
    require(p4["client"] == ("two Samba processes" if fallback else "smbprotocol 1.17.0"), "client type")
    case = source/"case-01"
    config = read(case/"case.json")
    require(config["arm"] == arm and config["kernel_notes_sha256"] == x.KERNEL
            and config["rx_usec"] == 250 and config["tx_usec"] == 0
            and (config["cap"], config["provider"], config["tx"]) ==
            (plan.CONFIGURATIONS[arm][0]*1024, *plan.CONFIGURATIONS[arm][1:]), "P4 profile")
    attempt = read(case/"attempt.json")
    if attempt["episodes"]:
        neg, sess = read(case/"negotiate.json"), read(case/"session.json")
        require(neg["negotiated_read_write_trans"][0] == config["cap"] and neg["dialect"] == "3.1.1"
                and neg["server_requires_signing"] and sess["ccm128"] == sess["cmac"] == 1, "negotiation")
    rows = collect(case,batch,arm,attempt)
    sources = {"artifact-"+k:digest for source_map in (proof,p4) for k,digest in source_map["sha256"].items()}
    require(all(re.fullmatch(r"[a-zA-Z0-9._-]+", k) and re.fullmatch(r"[a-f0-9]{64}", digest)
                for k,digest in sources.items()),"artifacts")
    sources.update({f"proof-{i}":digest for i,digest in enumerate(r.PROOFS,1)})
    for name in ("run.json","cleanup.json","close-provenance.json","p4-provenance.json"):
        sources[name] = sha((source/name).read_bytes())
    for name in ("case.json","group.jsonl","attempt.json","session.json","negotiate.json","telemetry-1.json"):
        if (case/name).is_file():
            sources["case-"+name] = sha((case/name).read_bytes())
    for label in EPISODES:
        for name in ("receipt.json","read-timeline.csv","second.csv","python.jsonl","cancel.json"):
            path = case/label/name
            if path.is_file():
                sources[label+"-"+name] = sha(path.read_bytes())
    windows = b"".join(map(encode,rows))
    manifest = x.metadata(batch, rows, sources, windows, b"")
    manifest.update(source_base=plan.BASE, planned_episodes=4, completed_episodes=len(attempt["episodes"]),
                    group_scope="master and direct children, snapshots on first record only",
                    outcome=attempt["status"], timing_eligible=False, attribution="requested_profile_only",
                    clients=["Samba timeline", "Samba timeline" if fallback else "smbprotocol 1.17.0"], probes="client and group samples",
                    uncertainty="client callback observations, server release time not observed")
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    (folder/"windows.jsonl").write_bytes(windows)
    (folder/"tcp.jsonl").write_bytes(b"")
    (folder/"manifest.json").write_bytes(encode(manifest))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",choices=PROFILES)
    parser.add_argument("source",type=Path)
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    print(export(args.batch,args.source,args.folder)["outcome"])
