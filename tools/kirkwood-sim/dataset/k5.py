"""Dataset 1.1 uses unmodified v1 tables with a separate, linked timing stream."""
import csv
from collections import Counter, defaultdict
from hashlib import sha256
from io import StringIO
from pathlib import Path
from statistics import median

from adapters.storage_roles import inventory, links
from dataset import _load, lines, export
from dataset.rules import decode, digest, check, unique, schema, public_summary

SCHEMA=(Path(__file__).resolve().parents[1]/"schemas/v1.1.json").read_bytes()
RULES=decode(SCHEMA)["$defs"]
EXTRA=("storage.jsonl","matrix.tsv","poll.jsonl","contrast.tsv","views/static.jsonl","views/local.jsonl")


def tsv(rows):
    out=StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=list(rows[0]),delimiter="\t",lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def contrast(rows):
    """Report differences on matched seeds and exclude incomplete triples from ranking."""
    by_case=defaultdict(lambda:defaultdict(dict))
    fields=("workload","phase_ns","engine","profile","mask_pct","mmio_ns","tail_ns","probe_ns","cpu_first")
    for row in rows:
        key=tuple(row[k] for k in fields)
        block=by_case[key][row["seed"]]
        check(row["stage"] not in block,"duplicate treatment")
        block[row["stage"]]=row
    for key,replicas in sorted(by_case.items()):
        check(all(set(x)=={"r4","c1","c2"} for x in replicas.values()),"missing treatment")
        valid=[x for x in replicas.values() if all(r["status"]=="success" for r in x.values())]
        for metric in ("cpu_ns","rx_p95_ns","app_wait_p95_ns","sata_p95_ns","fairness"):
            triples=[x for x in valid if all(r[metric] is not None for r in x.values())]
            values={stage:[x[stage][metric] for x in triples] for stage in ("r4","c1","c2")}
            diffs=[b-a for a,b in zip(values["c1"],values["c2"])]
            center={stage:median(v) if v else None for stage,v in values.items()}
            verdict="abstain"
            if diffs and len(diffs)==len(replicas):
                if not any(diffs):
                    verdict="tie"
                elif len(diffs)>=3 and min(diffs)*max(diffs)>0:
                    noise=sum(max(values[s])-min(values[s]) for s in ("c1","c2"))
                    if abs(median(diffs))>noise:
                        verdict="c2" if (median(diffs)<0) != (metric=="fairness") else "c1"
            yield dict(zip(fields,key),metric=metric,replicas=len(replicas),valid=len(triples),
                       **center,c2_minus_c1_min=min(diffs,default=None),
                       c2_minus_c1_median=median(diffs) if diffs else None,
                       c2_minus_c1_max=max(diffs,default=None),c1_c2=verdict)


def check_polls(data,polls):
    timed={r["run_id"]:r for r in data["runs"] if r["source_kind"]=="simulated"
           and r["assumptions"].get("engine")=="timed"}
    wanted={(d["run_id"],d["decision_id"]):d["time_ns"] for d in data["decisions"] if d["run_id"] in timed}
    outcomes={(o["run_id"],o["decision_id"]):o for o in data["outcomes"]}
    found=unique(((p["run_id"],p["decision_id"]),p) for p in polls)
    check(found.keys()==wanted.keys(),"timing links")
    last={}
    for key,p in sorted(found.items(),key=lambda item:(item[0][0],item[1]["entry_ns"],int(item[0][1][1:]))):
        check(last.get(key[0],0) is not None and last.get(key[0],0)<=p["entry_ns"],"overlapping poll")
        last[key[0]]=p["exit_ns"]
        schema(p,RULES["poll"],"timed callback")
        check(p["entry_ns"]==wanted[key],"entry")
        end=p["exit_ns"]
        outcome=outcomes[key]
        check(outcome["cpu_ns"]==p["cpu_ns"] and (end is None)==outcome["censored"],"linked outcome")
        main,ext=p["main_ns"],p["ext_ns"]
        check(main==sorted(main) and ext==sorted(ext) and len(ext)<=len(main)
              and all(a<=b for a,b in zip(main,ext)),"cause reads")
        check(p["rearm_ns"] is not None or p["last_main_to_write_ns"] is None,"phantom rearm")
        seq=[p["entry_ns"],*sorted(p["main_ns"]+p["ext_ns"]),p["complete_request_ns"],p["rearm_ns"],end]
        known=[t for t in seq if t is not None]
        check(known==sorted(known) and known[-1]<=timed[key[0]]["coverage_ns"],"order")
        check((p["rearm_ns"] is None)==bool(p["no_write"]),"missing write reason")
        if end is not None:
            check(end-p["entry_ns"]==p["cpu_ns"]+p["irq_overlap_ns"],"poll conservation")
            check(p["work"]["refill"]<=p["work"]["attempts"],"refill")
        if p["rearm_ns"] is not None:
            check(p["complete_result"] is not None and p["complete_request_ns"] is not None,"complete")
            check(p["main_ns"] and p["last_main_to_write_ns"]==p["rearm_ns"]-p["main_ns"][-1],
                  "last MAIN to write")


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path,campaign,matrix,polls,**metadata):
    check(not path.exists() or not any(path.iterdir()),"use a fresh directory")
    check_polls(campaign.data,polls)
    base=campaign.write(path/"v1",**metadata)
    export(path/"v1",path/"views")
    (path/"storage.jsonl").write_bytes(lines(links(campaign.data)))
    (path/"matrix.tsv").write_bytes(tsv(matrix))
    (path/"poll.jsonl").write_bytes(lines(polls))
    (path/"contrast.tsv").write_bytes(tsv(list(contrast(matrix))))
    meta=dict(schema_version="1.1",schema_hash=sha256(SCHEMA).hexdigest(),
              base_dataset_id=base["dataset_id"],git_sha=base["git_sha"],dirty=base["dirty"],
              migration="physical-1.1",controllers=inventory(),time_unit="ns",file_hashes={k:hash_file(path/k) for k in EXTRA},
              source_counts=dict(Counter(r["source_kind"] for r in campaign.data["runs"])))
    meta["dataset_id"]=digest(meta)
    (path/"manifest.json").write_bytes(lines([meta]))
    return meta


def validate(path):
    base,data=_load(path/"v1")
    meta=decode((path/"manifest.json").read_bytes())
    schema(meta,RULES["manifest"],"1.1")
    m=dict(meta)
    check(m.pop("dataset_id")==digest(m),"extension identity")
    check(meta["schema_hash"]==sha256(SCHEMA).hexdigest() and base["dataset_id"]==meta["base_dataset_id"],
          "wrong schema or base")
    check(all(meta[k]==base[k] for k in ("git_sha","dirty")),"source code identity")
    check(meta["file_hashes"]=={k:hash_file(path/k) for k in EXTRA},"extension digest")
    check(meta["source_counts"]==Counter(r["source_kind"] for r in data["runs"]),"source counts")
    check(meta["controllers"]==inventory() and (path/"storage.jsonl").read_bytes()==lines(links(data)),
          "controller roles")
    polls=[decode(line) for line in (path/"poll.jsonl").read_bytes().splitlines()]
    public_summary(polls)
    check_polls(data,polls)
    with (path/"matrix.tsv").open() as f:
        ids=unique((r["run_id"],r) for r in csv.DictReader(f,delimiter="\t"))
    statuses={r["run_id"]:r["status"] for r in data["runs"] if r["source_kind"]=="simulated"}
    check(ids.keys()==statuses.keys(),"matrix links")
    cpu={r["run_id"]:r["cpu_ns"] for r in data["outcomes"] if r["decision_id"] is None}
    for rid,row in ids.items():
        check(row["status"]==statuses[rid] and row["cpu_ns"]==str(cpu[rid]),"matrix outcome")
    return meta
