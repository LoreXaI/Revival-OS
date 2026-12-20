"""Recompute B1 contrasts from exported SIM-06 windows. No private harness."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

MIB = 1 << 20
ROOT = Path(__file__).resolve().parents[1] / "qualification-8m/sim06"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def rows(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    raw = (folder / "windows.jsonl").read_bytes()
    check(manifest["file_hashes"]["windows.jsonl"] == hashlib.sha256(raw).hexdigest(),
          "changed B1 windows")
    records = [json.loads(line) for line in raw.splitlines()]
    check(manifest["records"] == len(records) and manifest["batch_id"] == folder.name
          and all(r["session_id"] == folder.name for r in records), "incomplete B1 batch")
    return records


def memory(record):
    w = record["worker"]
    points = w["points"]
    a, b = points[0], points[-1]
    gets = record["gets"]
    n, size = len(gets), record["smb_bytes"]/MIB
    minor = b["minflt"] - a["minflt"]
    cpu = [(b[k]-a[k])*1000/a["clk_tck"] for k in ("user", "system")]
    check(w["worker_continuous"] and w["minor"] == minor == sum(s["minflt"] for s in w["segments"])
          and w["major"] == b["majflt"] - a["majflt"] and a["clk_tck"] == b["clk_tck"]
          and sum(cpu)*10**6 == record["worker_cpu_ns"], "worker endpoint totals")
    check(record["integrity"] and sum(g["local_bytes"] for g in gets) == size*MIB
          and len({g["local_bytes"] for g in gets}) <= 1, "unequal or incomplete GETs")
    return dict(run=record["run_id"], arm=record["provider_requested"], gets=n, mib=size,
                nfs_mib=record["nfs_bytes"]/MIB, minor=minor, major=w["major"],
                minor_per_mib=minor/size if size else None, minor_per_get=minor/n if n else None,
                minor_per_page=minor*w["page_bytes"]/(size*MIB) if size else None,
                user_ms=cpu[0], system_ms=cpu[1], cpu_ms_per_mib=sum(cpu)/size if size else None,
                rss_kib=[a["rss_kib"], b["rss_kib"]], hwm_kib=b["status_kib"]["VmHWM"],
                out_of_order=sum(g["out_of_order_count"] for g in gets),
                first_read_ns=record["first_read_ns"], max_read_gap_ns=record["max_read_gap_ns"],
                max_contiguous_gap_ns=record["smb_max_pause_ns"])


def slopes(series):
    """Finite differences within an arm. No adjustment for other work or order."""
    out = []
    for arm in ("software", "afalg"):
        cases = {(row["gets"], row["mib"]): row for row in series if row["arm"] == arm}
        check(len(cases) == sum(row["arm"] == arm for row in series), "duplicate contrast arm")
        for a, b in [((1, 16), (1, 48)), ((3, 12), (3, 48)),
                     ((1, 48), (3, 48)), ((3, 48), (12, 48)), ((1, 48), (12, 48))]:
            if a not in cases or b not in cases:
                continue
            left, right = cases[a], cases[b]
            per = "mib" if a[0] == b[0] else "gets"
            out.append(dict(arm=arm, runs=[left["run"], right["run"]], per=per,
                            slope=(right["minor"]-left["minor"])/(right[per]-left[per]),
                            nfs_delta_mib=right["nfs_mib"]-left["nfs_mib"]))
    return out


def probe(series):
    pairs = {}
    for r in series:
        pair = pairs.setdefault(r["pair_id"], {})
        check(r["instrumented"] not in pair, "duplicate probe state")
        pair[r["instrumented"]] = r
    results = []
    for name, pair in pairs.items():
        check(set(pair) == {True, False}, "missing probe control")
        on, off = pair[True], pair[False]
        calls, x = on["calls"], on["minor"]
        stages = {k: v["total"] for k, v in x["thread_by_stage"].items()}
        check(on["provider"] == off["provider"] and len(calls) == 137
              and [c["message_bytes"] for c in calls] == [122960]*136+[65616]
              and sum(c["thread_cpu_ns"] for c in calls) == on["gnutls_thread_cpu_ns"]
              and x["thread_inside_brackets"] == sum(stages.values())-stages["empty"]
              and x["process_span"] == x["process_inside_brackets"]+x["process_between_brackets"],
              "probe interval mismatch")
        def wall(r):
            return r["outer_end_ns"] - r["outer_start_ns"]
        def busy(r):
            return r["nas_busy_ticks"]*1000/r["clock_hz"]
        results.append(dict(pair=name, minor=x["process_span"], thread_by_stage=stages,
                            thread_percent=100*x["thread_inside_brackets"]/x["process_span"]
                            if x["process_span"] else None,
                            full_median_cpu_ns=median(c["thread_cpu_ns"] for c in calls[:-1]),
                            cpu_ms_per_mib=on["gnutls_thread_cpu_ns"]/1e6/16,
                            on_minus_off_ms=dict(client=(wall(on)-wall(off))/1e6, busy=busy(on)-busy(off),
                                                 span=on["nas_span_ms"]-off["nas_span_ms"])))
    return results


def contrast(batch):
    raw = rows(ROOT/batch)
    result = {"excluded": [r["run_id"] for r in raw if r["status"] != "success"]}
    ok = [r for r in raw if r["status"] == "success"]
    if batch == "b1-probe-01":
        result["pairs"] = probe(ok)
    else:
        result["windows"] = [memory(r) for r in ok]
        if batch == "b1-geometry-01":
            check(all(r["worker"]["sample_after_get"] is False for r in ok), "geometry samples")
            result["slopes"] = slopes(result["windows"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", choices=["b1-pilot-01", "b1-probe-01", "b1-geometry-01"])
    print(json.dumps(contrast(parser.parse_args().batch), indent=2, allow_nan=False))
