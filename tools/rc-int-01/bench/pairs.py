"""Review closed RC-INT-01 contrasts. No automatic eligibility or promotion."""
import argparse
import json
from pathlib import Path
from statistics import median

import matrix as m
import offline as o
import exchange as x


def load(folder):
    manifest = json.loads((folder/"manifest.json").read_bytes(),object_pairs_hook=x.unique)
    m.need(manifest["campaign_id"]==m.C and manifest["schema_version"]=="sim06-smb-v1"
           and manifest["fit_allowed"] is False and manifest["source_sha256"]["policy"]==
           m.sha((m.HERE/"policy.json").read_bytes()),"unrelated manifest")
    for filename in ("windows.jsonl","tcp.jsonl"):
        m.need(m.sha((folder/filename).read_bytes())==manifest["file_hashes"][filename], "digest drift")
    rows = [json.loads(v,object_pairs_hook=x.unique) for v in (folder/"windows.jsonl").read_bytes().splitlines()]
    m.need(len(rows)==manifest["records"] and rows,"record count")
    return manifest,rows


def compare_mac(a,b):
    """Both directions contribute to the six bins. Never label a single flow from them."""
    policy = m.P["conditions"]
    result = []
    aa,bb = a["eth_delta"],b["eth_delta"]
    for row in (aa,bb):
        m.need(all(o.uint(row[k]) for k in o.BINS+["good_frames_received","good_frames_sent"]), "MIB")
    for d,key in (("RX","good_frames_received"),("TX","good_frames_sent")):
        if d in a["direction"] and (not aa[key] or
                abs(aa[key]-bb[key])*10**6 > aa[key]*policy["max_F1_mac_frames_delta_ppm"]):
            result.append("frame_count_"+d)
    totals = [sum(r[k] for k in o.BINS) for r in (aa,bb)]
    if not all(totals):
        return result+["empty_histogram"]
    x0,x1 = totals
    if any(abs(aa[k]*x1-bb[k]*x0)*100 > x0*x1*policy["max_F1_bin_delta_pp"] for k in o.BINS):
        result.append("frame_mix")
    for row,total in zip((aa,bb),totals):
        names = {"rx-tcp-small":o.BINS[:2],"rx-tcp-large":o.BINS[-1:]}.get(a["load"])
        if names and 2*sum(row[k] for k in names)<=total:
            result.append("size_unconfirmed")
    return sorted(set(result))


def values(row):
    fields = m.metrics(row["load"])
    vals = {k:row.get(k) for k in fields}
    if "elapsed_ns" in vals:
        vals["elapsed_ns"] = row["end_ns"]-row["start_ns"]
    if "smb_bytes" in vals:
        vals["aggregate_bytes"] = vals["smb_bytes"]+row["nfs_bytes"]
    m.need(all(map(o.uint,vals.values())), "missing metric")
    return vals


def limits(calibration,workload):
    m.need(calibration["load"]==workload and not calibration["suspended"]
           and calibration["policy_sha256"]==m.sha((m.HERE/"policy.json").read_bytes()),
           "suspended or stale calibration")
    m.need(set(calibration["limits"])==set(m.metrics(workload)) and
           all(v["ok"] and o.uint(v["margin"]) and 0<v["margin"]<=v["maximum"]
               for v in calibration["limits"].values()), "invalid margin")
    return {k:v["margin"] for k,v in calibration["limits"].items()}


def contrast(a,b,margins):
    first,last = values(a),values(b)
    diffs = {k:last[k]-v for k,v in first.items()}
    return dict(control=a["session_id"]+"/"+a["run_id"],variant=b["session_id"]+"/"+b["run_id"],
                delta=diffs, beyond=[k for k,t in margins.items() if abs(diffs[k])>t],
                mismatch=compare_mac(a,b) if a["phase"]=="F1" else [])


def review(calibration,selected,blocks):
    work = calibration["load"]
    margins = limits(calibration,work)
    phase = "F1" if work in m.DRIVER else "F2"
    source = blocks[0][0]["source_kind"]
    m.need(source in ("physical","synthetic") and selected in ("R0","ETH-H","R1"), "scenario")
    spec = m.schedule(selected)

    all_rows = []
    for manifest,rows in blocks:
        expected = [r for r in spec if r["phase"]==phase and r["load"]==work and
                    r["session_id"]==rows[0]["session_id"]]
        plan_sha = m.sha(m.encode(m.schedule("common") if expected and m.is_common(expected[0]) else spec))
        m.need(manifest["source_kind"]==source and manifest["source_sha256"]["plan"]==plan_sha
               and not manifest["not_started"] and len(rows)==len(expected)
               and all(r["status"]=="success" and r["integrity"] is True and not r["guard_causes"]
                       and not r["loss"] and r["cache_matched"] is True and
                       all(r[k]==s[k] for k in x.CONFIG) for r,s in zip(rows,expected)),
               "incomplete, mismatched, or interrupted block")
        all_rows.extend(rows)
    m.need(len({r["source_row_sha256"] for r in all_rows})==len(all_rows), "repeated evidence")
    out = dict(source_kind=source,phase=phase,load=work,approval=False,
               aa_sha256=calibration["aa_sha256"], margins=margins)
    if phase=="F2":
        m.need(len(blocks)==1,"one Samba class and boot at a time")
        pairs = []
        controls = []
        for a,b in zip(all_rows[::2],all_rows[1::2]):
            c,v = (a,b) if a["stack"]=="S0" else (b,a)
            pairs.append(dict(contrast(c,v,margins),order=c["stack_order"]))
            controls.append(c)
        drift = contrast(controls[0],controls[-1],margins)
        ordered = {order:{k:median(p["delta"][k] for p in pairs if p["order"]==order)
                          for k in pairs[0]["delta"]} for order in ("01","10")}
        out.update(image=controls[0]["image"],pairs=pairs,by_order=ordered,drift=drift,
                   tx_shift_seen=any("tx_frames_per_s" in p["beyond"] for p in pairs),
                   drift_exceeded=bool(drift["beyond"]))
    else:
        m.need(len(blocks)==5,"both directions required")
        expected_ids = [r["session_id"] for r in spec if r["phase"]=="F1" and r["load"]==work]
        m.need(expected_ids==[r["session_id"] for r in all_rows], "F1 sequence")
        by_boot = [{r["replicate"]:r for r in rows} for _,rows in blocks]
        def compare(i,j):
            contrasts = [contrast(by_boot[i][rep],by_boot[j][rep],margins) for rep in (1,2,3)]
            return dict(pairs=contrasts,median={k:median(p["delta"][k] for p in contrasts)
                                               for k in margins},
                        unmatched=any(p["mismatch"] for p in contrasts))
        out.update(guard_forward=compare(0,1),guard_return=compare(4,3),
                   allocator_forward=compare(1,2),allocator_return=compare(3,2),
                   r0_drift=compare(0,4),eth_h_drift=compare(1,3))
    return out


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("selected",choices=["R0","ETH-H","R1"])
    cli.add_argument("calibration",type=Path)
    cli.add_argument("blocks",type=Path,nargs="+")
    a = cli.parse_args()
    cal = json.loads(a.calibration.read_bytes(),object_pairs_hook=x.unique)
    report = review(cal,a.selected,[load(p) for p in a.blocks])
    report["calibration_sha256"] = m.sha(a.calibration.read_bytes())
    report["manifests"] = [m.sha((p/"manifest.json").read_bytes()) for p in a.blocks]
    print(m.encode(report).decode(),end="")
