# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate anonymous process-local counters for the isolated observer."""
from collections import Counter
import sys

import exchange as e
from exchange import require, read

sys.path.insert(0,str(e.HERE.parent/"memory-8m"))
import sites

PROBE = "b6b6cb3d5565cc6e0700c9d5080d9040c2a7ec8f15a4d68d5f5e27b8b94dab82"


def reduced(calls):
    records = [{k:v for k,v in c.items() if k != "offsets"} for c in calls]
    return dict(site_records=records, site_summary=e.decode(e.encode(sites.summarize(records))),
                gnutls_thread_cpu_ns=sum(r["thread_cpu_ns"] for r in records))


def verify(row, lengths, *, ordered=True):
    calls = row["site_records"]
    actual = [c["message_bytes"] for c in calls]
    require((actual == lengths if ordered else Counter(actual) == Counter(lengths))
            and all(a["end_ns"] <= b["start_ns"] for a,b in zip(calls,calls[1:]))
            and all(row[k] == v for k,v in reduced(calls).items()), "site records")
    for i,c in enumerate(calls,1):
        m = c["minor_by_site"]
        require(set(m) == set(sites.SITES) and len(m)==c["site_count"]==14 and c["sequence"]==i
                and c["start_ns"] <= c["end_ns"] and all(map(e.uint, m.values()))
                and sum(m.values()) + c["unattributed_minflt"] == c["thread_minflt"]
                and e.uint(c["unattributed_minflt"]), "site reconciliation")
        pages = c["page_counts"]
        current = c["resident_pages"]
        require(set(current)==set(sites.SAMPLES) and set(pages)=={"initial","grown","source"}
                and all(v is None or 0<=v<=pages[k if k in ("grown","source") else "initial"]
                        for k,v in current.items()), "page counts")
        require(set(c["recurrence"]) == set(sites.FLAGS)
                and all(type(v) is bool for v in c["recurrence"].values())
                and set(c["missing_reason"])=={k for k,v in current.items() if v is None}, "site missingness")


def audit_cpu(row):
    a,b = row["nas_cpu"]
    delta = [y-x for x,y in zip(a["ticks"], b["ticks"], strict=True)]
    require(len(delta)==8 and min(delta)>=0 and a["hz"]==b["hz"]==row["clock_hz"]==100
            and b["uptime_ms"]-a["uptime_ms"]==row["nas_span_ms"]>0
            and row["nas_busy_ticks"]==sum(delta)-delta[3]-delta[4]
            and row["nas_softirq_ticks"]==delta[6], "site CPU")


def continuous(folder, batch, run):
    import reduce_b1 as b1
    require(folder.name.startswith("b1-sites-") and run["probe_sha256"]==PROBE
            and read(folder/"cleanup.json")["verified"] and not (folder/"scope.private.json").exists(),
            "open batch or unknown site observer")
    first = [("software",False),("software",True),("afalg",True),("afalg",False)]
    expected = [(i,arm,on) for i in [1,2] for arm,on in (first if i==1 else reversed(first))]
    plan = run["plan"]
    if len(plan)==2:
        expected = [x for x in expected if x[0]==1 and x[2]]
    require([(r["replica"],r["arm"],r["timing"]) for r in plan]==expected, "site plan")
    cases = sorted(folder.glob("case-*"))
    require(0 < len(cases)<=len(plan), "coverage")
    for i,case in enumerate(cases,1):
        p = plan[i-1]
        arm = p["arm"]
        require(case.name == f"case-{i:02d}" and read(case/"case.json")==p, "site case")
        item = dict(sequence=i, arm=arm)
        if (case/"attempt.json").exists():
            require(i==len(cases), "continued after interruption")
            yield dict(item, status="interrupted")
            return
        r = read(case/"result.json")
        provider = "cesa" if arm=="afalg" else "nettle"
        wire = read(case/"proof.json")["wire"]
        require(wire["verified_bytes"]==16*e.MIB and wire["message_bytes_histogram"]==e.geometry(122880)
                and r["provider"]==provider and all(r[k]==v for k,v in p.items())
                and r["client_end_ns"] - r["client_start_ns"] == r["client_wall_ns"], "site GET")
        endpoints = read(case/"endpoints.json")
        points = []
        for name in ("first","last"):
            raw = endpoints[name]
            require(len(raw["ticks"]) == 8 and all(map(e.uint, raw["ticks"])), "site CPU endpoint")
            points.append(dict(**e.take(raw,"uptime_ms hz"),ticks=raw["ticks"]))
        item.update(nas_cpu=points, status="observed", provider=provider, timing=p["timing"], replica=p["replica"],
                    **b1.numeric(r, ("client_start_ns","client_end_ns","nas_span_ms","nas_busy_ticks",
                                     "nas_softirq_ticks","clk_tck")))
        if p["timing"]:
            raw = (case/"aead.csv").read_bytes()
            data = reduced(sites.parse_site(raw,137))
            summary = data["site_summary"]
            require(r["aead"] == dict(summary, minor=summary["thread_minflt"],
                    thread_cpu_ns=data["gnutls_thread_cpu_ns"]), "site summary")
            item["sites"] = data
        else:
            require(r["aead"] is None and not (case/"aead.csv").exists(), "unexpected observer")
        yield item
    require(len(cases)==len(plan), "missing case")
