"""OPT-01. Offline replay of two isolated S1V1 stdout streams, never a transport."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

ORDERS = ["REF CTR U4 U8", "U8 U4 CTR REF", "U4 REF U8 CTR", "CTR U8 REF U4"]
NAMES = ORDERS[0].split()


def need(cond, message):
    if not cond:
        raise ValueError(message)


def parse(blob, mode, dry=False):
    tx = mode == "tx"
    need(mode in ("ram", "tx") and 0 < len(blob) <= 32768, "input")
    lines = blob.decode("ascii").splitlines()
    need(len(lines) == 18, "line count")
    prefix = "DRY " if dry and tx else ""
    need(lines.pop(0) == f"{prefix}S1V1 {mode} 49 100", "header or provider")
    tail = lines.pop().split()
    need(len(tail) == 5 and tail[:2] == ["DONE", "8" if tx else "16"], "incomplete")
    rss, peak, major = map(int, tail[2:])
    need(min(rss, peak, major) >= 0, "negative counts")
    if not dry:
        need(0 < rss <= peak <= (98304 if tx else 8192), "memory envelope")
    rows = []
    previous = 0
    for r, order in enumerate(ORDERS[:2 if tx else 4]):
        for k, name in enumerate(order.split()):
            fields = lines.pop(0).split()
            need(fields[:4] == ["ROW", str(r), str(k), name] and len(fields) == 13, "order")
            pre, process, wall, t0, t1, verify, minor, vsw, ivsw = map(int, fields[4:])
            need(t1 >= t0 >= previous and min(process, wall)>0, "clocks")
            need(min(pre, verify, minor, vsw, ivsw)>=0, "negative field")
            previous = t1
            row = dict(name=name, order=r, cpu=process/49e6, wall=wall/49e6,
                       throughput=49e9/wall, busy_ticks=t1-t0, cpu_global=(t1-t0)*10/49,
                       residual=(wall-process)/49e6, pre_ms=pre/1e6, check_ms=verify/1e6,
                       minflt=minor, voluntary=vsw, involuntary=ivsw)
            if tx:
                v = lines.pop(0).split()
                need(len(v)==50 and v[0]=="NS", "read count")
                ns = sorted(map(int, v[1:]))
                need(ns[0]>0 and 0<=wall-sum(ns)<1_000_000, "duration closure")
                need(pre and verify and t1>t0, "missing phase")
                if not dry:
                    need((t1-t0)*10_000_000 <= wall+30_000_000, "single core")
                row.update(p95=ns[46]/1e6, maximum=ns[-1]/1e6)
            rows.append(row)
    return dict(sha256=hashlib.sha256(blob).hexdigest(), rss=rss, peak=peak,
                major_including_startup=major, rows=rows)


def compare(ram, tx):
    costs = {n: median(t["cpu"] for t in ram["rows"] if t["name"]==n) for n in NAMES}
    pairs = {n: [x for x in tx["rows"] if x["name"]==n] for n in NAMES}
    base = pairs["CTR"]
    drift = max(t["cpu"] for t in base)/min(t["cpu"] for t in base)-1
    detail = {}
    for name in NAMES:
        rel = [dict(cpu_gain=1-t["cpu"]/b["cpu"], wall=t["wall"]/b["wall"]-1,
                    ticks=t["busy_ticks"]-b["busy_ticks"], p95=t["p95"]/b["p95"]-1,
                    maximum=t["maximum"]/b["maximum"]-1)
               for t,b in zip(pairs[name],base)]
        eligible = (name in ("U4","U8") and
                    all(x["cpu_gain"]>=.02 and x["cpu_gain"]>drift and x["wall"]<=.02
                        and x["ticks"]<=max(2, .02*b["busy_ticks"]) for x,b in zip(rel,base))
                    and not all(x["p95"]>.05 for x in rel)
                    and not all(x["maximum"]>.10 for x in rel))
        detail[name] = dict(vs_ctr=rel, passes_numeric=eligible,
                            ram_over_tx=[costs[name]/t["cpu"] for t in pairs[name]])
    scores = {n:min(x["cpu_gain"] for x in d["vs_ctr"]) for n,d in detail.items()
              if d["passes_numeric"]}
    choice = max(scores, key=scores.get) if scores else None
    if "U4" in scores and scores[choice]-scores["U4"]<=.01:
        choice = "U4"
    ctr_ref = [{key: x[key]/y[key]-1 for key in ("cpu","wall","cpu_global","p95","maximum")}
               for x,y in zip(base,pairs["REF"])]
    return dict(ram_cpu_ms_MiB=costs, ctr_vs_ref=ctr_ref, ctr_drift=drift, detail=detail,
                numeric_assembly_shortlist=choice, review_ctr=[k for k in ctr_ref[0]
                    if all(row[k]>0 for row in ctr_ref)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram",type=Path)
    parser.add_argument("tx",type=Path)
    parser.add_argument("--dry",action="store_true")
    args = parser.parse_args()
    ram = parse(args.ram.read_bytes(), "ram", args.dry)
    tx = parse(args.tx.read_bytes(), "tx", args.dry)
    result = dict(ram=ram,tx=tx,units="ms/MiB, MiB/s, tails ms, differences fractional, ticks 100Hz",
                  scope="dry" if args.dry else "conditional on B admission, ELF, provider, IRQ and return")
    if not args.dry:
        result.update(compare(ram,tx))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
