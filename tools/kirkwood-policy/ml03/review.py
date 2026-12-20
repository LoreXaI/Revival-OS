"""Read-only companion to the pre-registered CPU gate. Keeps failed arms visible."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import mean

from .campaign import ARMS, VISIBILITY
from ml02.scan import encoded, hashed, save


def change(ref, candidate, field):
    if not ref[field]:
        return None
    return 100*(1-candidate[field]/ref[field])


def describe(rows,arm):
    comparable = [(r["arms"]["c2"], r["arms"][arm]) for r in rows if not r["arms"]["c2"]["reasons"]]
    eligible = [(a,b) for a,b in comparable if not b["reasons"]]
    failures = Counter(reason for a,b in comparable for reason in b["reasons"])
    result = dict(total=len(rows), reference_ok=len(comparable), eligible=len(eligible),
                  reasons=dict(failures), locks_saved=0, longer_lock=0, polls_saved=0, cpu_saved_ns=0,
                  main_saved=0, ext_saved=0, max_lock_ns=None, max_tx_block=None,
                  checks=0, changes=0, fallbacks=0)
    for a,b in eligible:
        x,y = a["operations"],b["operations"]
        result["cpu_saved_ns"] += a["cpu_ns"]-b["cpu_ns"]
        result["locks_saved"] += x["tx_calls"]-y["tx_calls"]
        result["longer_lock"] += int(x["lock_span_ns"]<y["lock_span_ns"])
        result["polls_saved"] += a["polls"]-b["polls"]
        result["main_saved"] += x["collections"]-y["collections"]
        result["ext_saved"] += x["ext_reads"]-y["ext_reads"]
        result["max_lock_ns"] = max(result["max_lock_ns"] or 0,y["lock_span_ns"])
        result["max_tx_block"] = max(result["max_tx_block"] or 0,y["tx_block_peak"])
        for k in ("checks","changes","fallbacks"):
            result[k] += b.get("decisions",{}).get(k,0)
    for key in ("cpu_ns","max_poll_ns","tx_p99_ns","rx_p99_ns","sata_p99_ns","app_p99_ns"):
        values = [change(a,b,key) for a,b in eligible if a[key]]
        result[key+"_mean_pct"] = mean(values) if values else None
        result[key+"_worst_pct"] = min(values,default=None)
    return result


def compare(rows):
    a,b = ([r for r in rows if r["visibility"]==v] for v in VISIBILITY)
    changes = {arm:Counter() for arm in ARMS}
    examples = {}
    for x,y in zip(a,b,strict=True):
        if x["scenario"]!=y["scenario"]:
            raise ValueError("unpaired input")
        for arm in ARMS:
            left,right = x["arms"][arm],y["arms"][arm]
            if left["reasons"] or right["reasons"]:
                changes[arm]["ineligible_both" if left["reasons"] and right["reasons"] else "eligibility_flip"]+=1
                continue
            u,v = x["arms"]["c2"],y["arms"]["c2"]
            d,e = u["cpu_ns"]-left["cpu_ns"],v["cpu_ns"]-right["cpu_ns"]
            label = "reversal" if d*e<0 else "tie_change" if bool(d)!=bool(e) else "same_order"
            changes[arm][label]+=1
            if label=="reversal":
                examples.setdefault(arm,dict(name=x["name"],batch_saved_ns=d,early_saved_ns=e))
    return dict(counts=changes,first_reversal=examples)


def pool(rows):
    result = {}
    for hold in ("0","100000","1000000","5000000"):
        data = [r["arms"]["c2"]["reuse"][hold] for r in rows if not r["arms"]["c2"]["reasons"]]
        reused = sum(d["reused"] for d in data)
        offered = reused+sum(d["fresh"] for d in data)
        result[hold]=dict(reused=reused,successful=offered,avoided_pct=100*reused/offered if offered else None,
                          peak_tokens=max((d["peak_off_ring"] for d in data),default=None))
    return result


def gate_check(meta):
    def permitted(s):
        oracle=s["oracle_vs_fixed"]
        return oracle["n"]==s["n"] and oracle["n"]>0 and oracle["mean_pct"]>1
    return {k:all(permitted(v["splits"][s]) for s in ("train","validation"))
            for k,v in meta["summary"].items()}


def generate(folder, stage, dest):
    meta = json.loads((folder/"gate.json").read_bytes())
    paths = {"development.jsonl":meta["sha256"]}
    if stage=="final":
        final = json.loads((folder/"final.json").read_bytes())
        if final["gate_sha256"]!=hashed(folder/"gate.json"):
            raise ValueError("gate changed")
        paths["test.jsonl"]=final["test_sha256"]
    rows = []
    for path,sha in paths.items():
        if hashed(folder/path)!=sha:
            raise ValueError("input drift")
        rows.extend(map(json.loads,(folder/path).read_text().splitlines()))
    result = dict(gate_check=gate_check(meta),sensitivity={},reuse={},source=paths)
    table = []
    for split in sorted(set(r["split"] for r in rows)):
        group = [r for r in rows if r["split"]==split]
        result["sensitivity"][split]=compare(group)
        for vis in VISIBILITY:
            subset = [r for r in group if r["visibility"]==vis]
            result["reuse"][split+"_"+vis]=pool(subset)
            for family in ["all"]+sorted(set(r["family"] for r in subset)):
                episodes = [r for r in subset if family=="all" or r["family"]==family]
                for arm in ARMS:
                    table.append(dict(split=split,visibility=vis,family=family,arm=arm,**describe(episodes,arm)))
    dest.mkdir(parents=True,exist_ok=False)
    with (dest/"effects.tsv").open("x",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=table[0],delimiter="\t",lineterminator="\n")
        writer.writeheader()
        for row in table:
            writer.writerow({k:encoded(v) if isinstance(v,dict) else "NA" if v is None else v for k,v in row.items()})
    result["effects_sha256"]=hashed(dest/"effects.tsv")
    save(dest/"review.json",result)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("stage",choices=["dev","final"])
    cli.add_argument("dest",type=Path)
    args=cli.parse_args()
    generate(args.folder,args.stage,args.dest)
