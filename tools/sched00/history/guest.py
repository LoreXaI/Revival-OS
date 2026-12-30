"""SCHED-00. Offline replay from pinned Git objects, no checkout or guest."""
import gzip
import hashlib
import json
import os
import statistics
import subprocess

BASE = "wiki/docs/testing/evidence"
REVISIONS = {
    "sim08/v2": "e6eb48382773b84af0e2c61d062f452ffea8f821",
    "raid1-opt-01/v4": "b79d1630ad4456c58223d8be8f7c869d3c143759",
    "r-ml-01/v1": "877b5ef9f40f741ed0ed07fb0ba9ff4078f9bb2d",
    "r-ml-02/v1": "bfaff82c86a7f30978f093dc150697c92462238e",
}
DOSE = 130944 / 2048


def check(ok, where):
    if not ok:
        raise ValueError(where)


def load(sources, name, topic="r-ml-02/v1"):
    def read(file):
        return subprocess.check_output(
            ["git", "show", f"{REVISIONS[topic]}:{BASE}/{topic}/{file}"],
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1"))
    file = name + (".json.gz" if name == "pause-samples" else ".json")
    raw = read(file)
    pin = hashlib.sha256(raw).hexdigest()
    check(f"{pin}  {file}" in read("SHA256SUMS.txt").decode().splitlines(), file)
    sources[f"{BASE}/{topic}/{file}"] = pin
    return json.loads(gzip.decompress(raw) if file.endswith(".gz") else raw)


def pressure(data):
    out = {}
    for order in ("early", "late"):
        live = data["runs"][order + "-on"]
        classified = data["runs"][order + "-classes"]
        for phase in ("outside", "inside"):
            row, = [dict(zip(data["columns"], r, strict=True))
                    for r in live["by_site"] if r[:2] == [phase, 2]]
            tick = dict(zip(data["tick_columns"], live["by_tick"][phase], strict=True))
            actors = dict(zip(data["ready_columns"], classified[phase + "_ready"], strict=True))
            histogram = live["runnable"][phase + "2"]
            check(sum(histogram.values()) == row["count"] and
                  actors["all"] == actors["consistent"], order)
            out[order + "-" + phase] = {
                "decision": {k: row[k] for k in ("other", "count", "need", "switched")},
                "three_or_more": sum(n for k, n in histogram.items() if int(k) >= 3),
                "tick": {k: tick[k] for k in ("multi", "total", "smbd")},
                "separate_scan": {k: actors[k] for k in ("all", "raid1d_only", "raid1d", "smbd")}}
    return out


def depth(data):
    out = {}
    for r in data["data"]["grid.json"]["rows"]:
        if r["module"] == "C4" and not r["probe"] and r["policy"] == "native":
            v = r["intervals_ns"]
            check(len(v) == 64 and r["cap"] == 200000, "depth")
            out[f"{r['order']}-{r['depth']}"] = round(sorted(v)[60]/1e6, 3)
    check(len(out) == 8, "depth pairs")
    return out


def reserve(data):
    out = {}
    for rule, base in (("R", "C4"), ("ML", "R")):
        cases = [v[rule][base] for k, v in data["test"].items() if k.startswith("test/512-")]
        check(len(cases) == 18, rule)
        out[rule + "/" + base] = dict(
            passes=sum(v["passes"] for v in cases), pairs=len(cases),
            median_pct={k: round(statistics.median(v["pct"][k] for v in cases), 4)
                        for k in ("p95", "service", "total_ms", "ticks")})
    return out


def values(row, columns):
    return [round(row[k], 4) if type(row[k]) == float else row[k] for k in columns.split()]


def durations(sources, name):
    """Light runs only. Each LAT record has 32 (offset, duration) pairs."""
    raw = {"results": "samples", "latency": "pause-samples",
           "paced": "gate", "ram": "ram-samples"}[name]
    out = {}
    for boot in load(sources, raw):
        panel, tag, order = boot["name"].split("-")
        if tag != "LDMIA":
            continue
        row = None
        for line in boot.get("points", boot.get("records")):
            if line[0] == "POINT":
                _, label, limit, local, job, pool, mask, depth = line
                if label in ("C", "D") and job != "solo":
                    check(depth == "4" and pool == "2", "geometry")
                    row = out.setdefault((panel, job, order, label), [])
                    check(not row, "duplicate phase")
                else:
                    row = None
            if line[0] == "LAT" and row is not None:
                check(int(line[1]) == len(row) and len(line) == 66, "lat")
                row.extend(int(v)/1e6 for v in line[3::2])
    return out


def readers(sources):
    columns = ("rate overlap_rate total_ms app_rate p95 p99 maximum ticks cpu_ms_MiB "
               "drains calls at4 start_offset_ms p50 over5ms")
    out, counts, solo = {}, {}, {}
    pacing = {"gate": "8/12", "again": "8/12", "small": "2/3", "confirm": "2/3",
              "headroom": "2/5", "verify": "2/5"}
    for name in ("results", "paced", "latency", "ram"):
        data = load(sources, name)
        times = durations(sources, name)
        selected = {}
        for r in data["rows"]:
            if r["tag"] != "LDMIA" or r["label"] not in ("C", "D"):
                continue
            if name == "latency" and r["panel"] not in pacing:
                continue
            if r["job"] == "solo":
                solo[str(r["limit"]) + "-" + r["order"]] = values(dict(r, p50=None), columns)
                continue
            key = r["panel"], r["job"], r["order"]
            check(r["live"] == 1 and abs(r["rate"] * r["total_ms"]/1000 - DOSE) < 1e-6,
                  key)
            check(r["balance"] == 0 and not r.get("detail"), key)
            check(r["label"] not in selected.setdefault(key, {}), key)
            t = sorted(times[(*key, r["label"])])
            n = 64 if r["job"] in ("spread", "short") else 1024
            check(len(t) == n and t[0] > 0 and t[-1] == r["maximum"], key)
            check(t[(n*95+99)//100-1] == r["p95"], key)
            check(n == 64 or t[(n*99+99)//100-1] == r["p99"], key)
            selected[key][r["label"]] = dict(r, p50=t[n//2-1])
        for (panel, job, order), rows in selected.items():
            c, d = rows["C"], rows["D"]
            check(c["calls"] == 0 and d["calls"] <= d["drains"], panel)
            free = c["limit"] == 200000
            policy = "free" if free else pacing.get(panel, "native16")
            delta = {k: (d[k]/c[k] - 1)*100 for k in ("rate", "overlap_rate", "p95")}
            matched = None if free else max(abs(delta[k]) for k in ("rate", "overlap_rate")) <= 3
            within = None if free else max(abs(r["rate"]/16-1) for r in (c, d)) <= .03
            pair, = [p for p in data["pairs"] if (p["tag"], p["pair"], p["panel"],
                     p["job"], p["order"]) == ("LDMIA", "D/C", panel, job, order)]
            check(pair["matched"] is matched and
                  all(abs(pair["pct"][k]-delta[k]) < 1e-8 for k in delta), panel)
            out[f"{name}/{panel}/{job}/{order}"] = dict(
                C=values(c, columns), D=values(d, columns), policy=policy,
                both_rates_match=matched, both_whole_on_target=within,
                p95_pct=round(delta["p95"], 3))
            group = f"{policy}/{job}/" + ("ram" if name == "ram" else "file")
            record = counts.setdefault(group, dict(pairs=0, matched=0, on_target=0, pass_R=0))
            record["pairs"] += 1
            if matched:
                record["matched"] += 1
                if within:
                    record["on_target"] += 1
                    if pair["service"] and pair["continuity"]:
                        record["pass_R"] += 1
    check(len(out) == 26 and len(solo) == 4, "reader coverage")
    counts["free/short/file"].update(matched=None, on_target=None, pass_R=None)
    return dict(columns=columns.split(), solo_C=solo, pairs=out, counts=counts)


def mixed(data):
    fields = "rate app_ms total_ms ticks cpu_ms_MiB write_waits drains yields"
    rows = {}
    for r in data["rows"]:
        if r["helper"] == "LDMIA" and r["profile"] in ("C", "D"):
            key = r["case"] + "/" + r["order"]
            check(abs(r["rate"] * r["total_ms"]/1000 - DOSE) < 1e-6, key)
            jobs = [values(j, "ms p95 max") for j in r["jobs"]]
            rows.setdefault(key, {})[r["profile"]] = values(r, fields) + jobs
    check(len(rows) == 16 and all(sorted(p) == ["C", "D"] for p in rows.values()), "mixed")
    service = {r["helper"] + r["profile"] + "/" + r["service"]:
               values(r, "md_read_sectors drains yields") for r in data["services"]}
    check(len(service) == 12, "service")
    return dict(columns=fields.split() + ["reader_ms_p95_max", "peer_ms_p95_max"],
                pairs=rows, service_columns=["md_read_sectors", "drains", "yields"],
                loopback=service, notices=data["notices"])


def report():
    sources = {}
    return dict(commits=REVISIONS, sha256=sources,
                sim08=pressure(load(sources, "pressure", "sim08/v2")),
                C4_depth_p95_ms=depth(load(sources, "paired", "raid1-opt-01/v4")),
                C4_512=reserve(load(sources, "summary", "r-ml-01/v1")),
                LDMIA=readers(sources), mixed=mixed(load(sources, "mixed")))


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, separators=(",", ":"), allow_nan=False))
