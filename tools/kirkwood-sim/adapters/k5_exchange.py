"""Offline K5 v1 package verifier. No external tools or paths from the manifest."""
import argparse
from hashlib import sha256
from pathlib import Path
from dataset.rules import schema, decode, check, public_summary, encode, unique

ROOT = Path(__file__).resolve().parents[1] / "contracts/k5-v1"
DEFS = decode((ROOT / "schema.json").read_text())["$defs"]
REF = ("session_id", "run_id", "window_id")


def row_check(row, table):
    schema(row, DEFS[table], table)
    public_summary(row)
    encode(row)  # Reject non-finite numbers, including unknown extension fields.
    for field, value in row.items():
        if value is None and not (field=="stop_reason" and row["status"]=="success"):
            check(row["missing_reason"].get(field), "missing reason for "+field)


def window_check(w, m):
    row_check(w,"windows")
    if w["status"]!="success":
        check(w["stop_reason"],"stop reason")
    else:
        check(w["stop_reason"] is None,"success with reason")
        check(w["integrity"] is not False,"failed integrity")
    if w["irq"] is not None:
        for vector,delta in w["irq"].items():
            check(vector.isdecimal(),"IRQ vector")
            check(delta is not None or w["missing_reason"].get("irq."+vector),"missing IRQ reason")
    if None not in (w["dashboard_p95_ns"],w["dashboard_p99_ns"]):
        check(w["dashboard_p95_ns"] <= w["dashboard_p99_ns"],"dashboard order")
    for start, end in (("start_ns","end_ns"), ("counter_start_ns","counter_end_ns")):
        a, b = w[start], w[end]
        if a is not None and b is not None:
            check(a <= b and (a < b or w["status"]!="success"), "interval")
            if start=="start_ns":
                for field in ("useful_ns","coverage_ns"):
                    check(w[field] is None or w[field] <= b-a, "window duration")
            elif w["cpu_ns"] is not None:
                check(w["cpu_ns"] <= b-a,"single core")
    if w["softirq_ns"] is not None and w["cpu_ns"] is not None:
        check(w["softirq_ns"] <= w["cpu_ns"],"softirq included in CPU")
    for p in ("dashboard_p95_ns","dashboard_p99_ns"):
        check(w[p] is None or w["dashboard_count"], "dashboard count")
    if None not in (w["read_max_bytes"],w["read_actual_bytes"]):
        check(w["read_actual_bytes"] <= w["read_max_bytes"],"READ size")
    for x in w.get("storage",[]):
        check(x["controller_id"] in {c["controller_id"] for c in m["controllers"] if c["bound"]},
              "storage host")
        check("port" in x and (x["port"] is not None or x["missing_reason"].get("port")), "storage port")
        if x["port"] is not None:
            limit=4 if x["controller_id"]=="pcie_7042" else 2
            check(type(x["port"]) is int and 0 <= x["port"] < limit,"local port")


def ratios(w, m):
    """CPU is already inclusive. Respect both the domain and exact coverage."""
    a,b=w["start_ns"],w["end_ns"]
    if (w["status"]!="success" or w["integrity"] is not True or
            None in (a,b,w["cpu_ns"],w["smb_bytes"],w["nfs_bytes"]) or
            m["clock"]["app"] != m["clock"]["counter"] or
            (a,b) != (w["counter_start_ns"],w["counter_end_ns"]) or
            b-a != w["useful_ns"] or w["coverage_ns"] != w["useful_ns"]):
        return None
    size=w["smb_bytes"]+w["nfs_bytes"]
    return w["cpu_ns"]/1e6*1048576/size if size and b>a else None


def ref(row):
    return tuple(row[k] for k in REF)


def poll_check(p):
    if "histogram_id" in p:
        row_check(p,"histogram")
        edges=p["edges_ns"]
        check(edges==sorted(set(edges)) and len(edges)==len(p["counts"])+1 and p["counts"],"bins")
        return p["histogram_id"]
    row_check(p,"poll")
    for key in ("main_ns","ext_ns"):
        stamps=p[key] or []
        check(stamps == sorted(stamps),"cause order")
    if p["main_ns"] is not None and p["ext_ns"] is not None:
        main,ext=p["main_ns"],p["ext_ns"]
        check(len(ext)<=len(main) and all(a<=b for a,b in zip(main,ext)),"EXT before MAIN")
    causes=sorted((p["main_ns"] or [])+(p["ext_ns"] or []))
    times=[p["entry_ns"],*causes,p["complete_request_ns"],p["rearm_ns"],p["exit_ns"]]
    known=[t for t in times if t is not None]
    check(known==sorted(known),"poll order")
    if None not in (p["entry_ns"],p["exit_ns"],p["irq_overlap_ns"]):
        check(p["irq_overlap_ns"] <= p["exit_ns"]-p["entry_ns"], "IRQ duration")
    if None not in (p["refill_success"],p["refill_attempts"]):
        check(p["refill_success"]<=p["refill_attempts"],"refill count")
    return p["poll_id"]


def load(path):
    path=Path(path)
    m=decode((path/"manifest.json").read_text(encoding="utf-8"))
    row_check(m,"manifest")
    hosts=unique((c["controller_id"],c) for c in m["controllers"])
    check(set(hosts)=={"pcie_7042","soc_kirkwood"},"both SATA hosts required")
    for name,c in hosts.items():
        check(c["ports"] == (4 if name=="pcie_7042" else 2),"port count")
        for field,value in c.items():
            check(value is not None or c["missing_reason"].get(field),"missing SATA reason")
        if c["bound"] is False:
            check(all(c[k] is None for k in ("ncq","sata_count","sata_usec")), "inactive metrics")
    names=set(m["file_hashes"])
    check({"windows.jsonl","tcp.jsonl"} <= names <= {"windows.jsonl","tcp.jsonl","poll.jsonl"},
          "data file names")
    check({f.name for f in path.glob("*.jsonl")}==names,"unlisted data")
    data={"poll":[]}
    for name in sorted(names):
        f=path/name
        check(not f.is_symlink(),"symlink")
        raw=f.read_bytes()
        check(sha256(raw).hexdigest()==m["file_hashes"][name], "digest "+name)
        data[name[:-6]]=[decode(line) for line in raw.decode("utf-8").splitlines()]
    windows=unique((ref(w),w) for w in data["windows"])
    check(windows,"empty batch")
    intervals={}
    for w in windows.values():
        window_check(w,m)
        if None not in (w["start_ns"],w["end_ns"]):
            intervals.setdefault(ref(w)[:2],[]).append((w["start_ns"],w["end_ns"]))
    for group in intervals.values():
        ordered=sorted(group)
        check(all(a[1]<=b[0] for a,b in zip(ordered,ordered[1:])),"overlapping windows")
    unique((ref(t)+(t["flow_id"],),t) for t in data["tcp"])
    for t in data["tcp"]:
        row_check(t,"tcp")
        check(ref(t) in windows,"orphan flow")
        if t["continuous"] is not True:
            check(t["bytes_delta"] is None and t["retrans_delta"] is None,"replaced socket")
    unique((ref(p)+(poll_check(p),),p) for p in data["poll"])
    check(all(ref(p) in windows for p in data["poll"]),"orphan poll")
    return m,data


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path",type=Path)
    manifest,records=load(cli.parse_args().path)
    print(manifest["batch_id"],manifest["source_kind"],{k:len(v) for k,v in records.items()})
