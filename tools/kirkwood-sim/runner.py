"""Generate, validate and export offline Kirkwood experiments."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path
import subprocess

from adapters.physical import add_physical
from adapters.simulation import simulate
from dataset import Campaign, export, indexed, lines, validate

ROOT = Path(__file__).resolve().parent


def inputs():
    files = ("profiles/baseline/inputs.json", "profiles/costs.json", "profiles/workloads.py",
             "adapters/physical/sources.json", "adapters/physical/split.json",
             "adapters/physical/observations.jsonl", "adapters/eth_inputs.json",
             "adapters/eth_expected.json", "adapters/simulation.py")
    return [dict(path=p,sha256=sha256((ROOT/p).read_bytes()).hexdigest()) for p in files]


def summary(data, traces):
    scenarios = indexed(data["scenarios"],"scenario_id")
    configs = indexed(data["configs"],"config_id")
    windows = indexed([w for w in data["windows"] if w["window_id"]=="w0"],"run_id")
    with StringIO(newline="") as out:
        writer = csv.writer(out,delimiter="\t",lineterminator="\n")
        names = ("polls","irq_eth","irq_sata","drops","cpu_ns","irq_off_ns",
                 "rx_p95_ns","tx_p95_ns","sata_p95_ns","app_p95_ns")
        writer.writerow(["family","mode","profile","seed","stage","credit","status","offset_ns","cpu_first",*names,"run_id"])
        for r in data["runs"]:
            if r["source_kind"]!="simulated":
                continue
            s, c = scenarios[r["scenario_id"]], configs[r["config_id"]]
            w = windows[r["run_id"]]
            metrics = {**w["raw_deltas"], **w["metrics"]}
            writer.writerow([s["family_id"],s["workload"],r["assumptions"]["profile"],s["seed"],
                             c["driver_stage"],c["tx_credit"],r["status"],
                             traces.get(r["run_id"], (None,))[0],int(r["assumptions"]["cpu_first"]),
                             *(metrics.get(k) for k in names),r["run_id"]])

        return out.getvalue().encode()

def generate(path, mode):
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
    sha,dirty = git("rev-parse","HEAD"), bool(git("status","--porcelain"))
    c = Campaign()
    add_physical(c)
    traces = {} if mode=="physical" else simulate(c,small=mode=="sample")
    extra = {}
    if traces:
        extra["matrix.tsv"] = summary(c.data,traces)
        trace = (dict(run_id=rid, offset_ns=t, cpu_first=first, **event)
                 for rid,(t,first,events) in traces.items() for event in events)
        extra["timeline.jsonl"] = lines(trace)
    if path.exists() and any(path.iterdir()):
        raise ValueError("use an empty destination for each campaign")
    info = c.write(path,git_sha=sha,dirty=dirty,source_refs=inputs(),license="GPL-3.0-or-later",
                   supplements=extra)
    print({k:len(v) for k,v in c.data.items()})
    print(Counter(r["status"] for r in c.data["runs"]))
    print("dirty",dirty,info["dataset_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    for name in ("sample","full","physical","validate","export"):
        command = sub.add_parser(name)
        command.add_argument("dataset",type=Path)
        if name=="export":
            command.add_argument("dest",type=Path)
    h3 = sub.add_parser("h3", help="replay physical H3 and DIAG v2 evidence without fitting")
    h3.add_argument("dataset", type=Path)
    h3.add_argument("--closed", type=Path, help="attested ordinary H3 closed-dashboard receipt")
    args = parser.parse_args()
    if args.action == "h3":
        from diagv3.observations import generate as generate_h3
        return generate_h3(args.dataset, args.closed)
    if args.action=="validate":
        print(validate(args.dataset)["dataset_id"])
    elif args.action=="export":
        print(export(args.dataset,args.dest))
    else:
        generate(args.dataset,args.action)


if __name__=="__main__":
    main()
