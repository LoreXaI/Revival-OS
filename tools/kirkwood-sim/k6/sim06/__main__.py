# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-06 replay. Use a new directory outside the checkout."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import median

from dataset.k5 import tsv
from dataset.rules import encode, digest, check
from profiles.workloads import shifted
from .application import Application, READS, STOCK, GATHER, STREAM, geometry, MIB
from .ethernet import matrix, SEEDS, STAGES, TimedMain

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
K5 = "d2e34187354970327c84348bb04cd34e37b64ccb"
ARBITER_SHA256 = "c00845706ef4bc57f787cf7e8c73cd5e9273851dedd33d7d4bd1737c754a990d"
K5_DATA = LAB/"examples/k5/exchange"
METRICS = ("smb_pause_ns","smb_Bps","nfs_Bps","throughput_Bps",
           "cpu_ms_MiB","irq_MiB","irq_eth_per_s")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def encode_rows(rows):
    return "".join(encode(r)+"\n" for r in rows).encode()


def paired(rows):
    groups = defaultdict(lambda:defaultdict(dict))
    for r in rows:
        k = (r["phase_ns"],r["main_pct"],r["mask_pct"])
        groups[k][r["seed"]][r["stage"]] = r
    for (phase,main,mask),g in sorted(groups.items()):
        check(set(g)==set(SEEDS), "incomplete seeds")
        check(all(set(x)==set(STAGES) for x in g.values()),"missing configuration")
        valid = [x for x in g.values() if all(r["status"]=="success" for r in x.values())]
        for metric in ("cpu_ns","rx_p95_ns","app_wait_p95_ns","sata_p95_ns"):
            pairs = [x for x in valid if all(r[metric] is not None for r in x.values())]
            diff = [x["c2"][metric]-x["c1"][metric] for x in pairs]
            central = {s:median(x[s][metric] for x in pairs) if pairs else None for s in STAGES}
            yield dict(phase_ns=phase,main_pct=main,mask_pct=mask,metric=metric,
                       valid=len(pairs), **central, c2_minus_c1_min=min(diff,default=None),
                       c2_minus_c1_median=median(diff) if diff else None,
                       c2_minus_c1_max=max(diff,default=None),
                       missing_reason="" if pairs else "no complete comparison")


def forecast(app):
    """Distinguish uncertainty over assumptions from historical variation."""
    for batch in ("retrospective","prospective"):
        with (K5_DATA/batch/"scores.tsv").open() as f:
            obs = {(r["nfs"],int(r["read_bytes"]),r["metric"]):r
                   for r in csv.DictReader(f, delimiter="\t")}
        for offer in ("8","free"):
            for read in READS:
                rows = [r for r in app if r["nfs"]==offer and r["read_bytes"]==read and
                        r["profile"]==STOCK and r["status"]=="success" and r["arbiter"]=="off"]
                for key in METRICS:
                    w = obs.get((offer,read,key))
                    kk = float(w["predicted_median"]) if w else None
                    observed = float(w["observed_median"]) if w else None
                    linear = kk * read / READS[0] if key=="smb_pause_ns" else kk
                    nominal = [r[key] for r in rows if r["depth"]==4 and r["observer_ns"]>0]
                    check(len(nominal)==len(SEEDS),"missing scenario")
                    pred = median(nominal)
                    timed = [r[key] for r in rows if r["observer_ns"]>0]
                    probe = [r[key] for r in rows if r["observer_ns"]==0 and r["depth"]==4]
                    def error(v):
                        return abs(v-observed) if observed is not None else None
                    yield dict(history=batch,nfs=offer,read_bytes=read,metric=key,
                               historical_n=int(w["n"]) if w else 0,
                               historical_min=w["observed_min"] if w else None,observed=observed,
                               historical_max=w["observed_max"] if w else None,
                               k4=kk,linear=linear,sim06=pred,
                               abs_k4=error(kk),abs_linear=error(linear),abs_sim06=error(pred),
                               scenario_min=min(timed),scenario_max=max(timed),
                               immediate_local=median(probe),
                               missing_reason="" if w else "no common client/server interval")


def application_runs(out, arbiter=None):
    rows, trace = [], []
    def add(read,offer,seed,depth=4,profile=STOCK,tick=100000000,bus="off",capture=False):
        a = Application(read,offer,seed,depth=depth,profile=profile,tick=tick,trace=capture,
                        arbiter=arbiter(bus) if bus!="off" else None)
        r = a.run()
        r["arbiter"] = bus
        r["pair_id"] = digest([offer,seed,depth,profile,tick,bus])
        r["run_id"] = digest([r["pair_id"],read])
        rows.append(r)
        if capture:
            trace.extend(dict(run_id=r["run_id"],**event) for event in a.trace)
    for offer in ("8","free"):
        for read in READS:
            for seed in SEEDS:
                add(read,offer,seed,capture=seed==SEEDS[0] and offer=="free")
                add(read,offer,seed,depth=2)
                add(read,offer,seed,tick=0)
            for profile in (GATHER, STREAM):
                add(read,offer,SEEDS[1],profile=profile)
            if arbiter:
                for bus in ("none","low","high"):
                    add(read,offer,SEEDS[1],bus=bus)
    (out/"app.jsonl").write_bytes(encode_rows(rows))
    return rows,trace


def geometry_check():
    data = json.loads((K5_DATA/"bench.json").read_bytes())["geometry"]
    for row in data:
        read = row["read_bytes"]
        check(geometry(read)["message_bytes"]==row["message_bytes"],"CCM geometry")
        n, tail = divmod(16*MIB,read)
        check((n,tail)==(row["full_messages"],row["file_tail_bytes"]), "file residue")
        if tail:
            check(geometry(tail)["message_bytes"]==row["tail_message_bytes"],"last response")
        if row["modeled_stream96_tail_bytes"] is not None:
            check(geometry(read,STREAM)["stream_residue_bytes"]==row["modeled_stream96_tail_bytes"],
                  "stream residue")
    return data


def generate(out, arbiter_path=None):
    if arbiter_path:
        check(fingerprint(arbiter_path)==ARBITER_SHA256, "unexpected SATA-06 arbiter")
    out.mkdir(parents=True,exist_ok=False)
    checkpoints = {}
    eth,trace = [],[]
    for row,events in matrix():
        eth.append(row)
        trace.extend(dict(run_id=row["run_id"],**e) for e in events)
    check(len(eth)==243 and len({r["run_id"] for r in eth})==243,"matrix")
    (out/"ethernet.jsonl").write_bytes(encode_rows(eth))
    (out/"paired.tsv").write_bytes(tsv(list(paired(eth))))
    for offset in (2000,60000):
        m = TimedMain("c2").run(shifted(offset),100000)
        waits = [end-ready-used for name,ready,end,used in m.clock.jobs if name=="producer"]
        checkpoints[str(offset)] = dict(wait_ns=waits[0],cpu_ns=m.clock.now-m.clock.totals["idle"])
    arbiter = runpy.run_path(str(arbiter_path))["Arbiter"] if arbiter_path else None
    app,events = application_runs(out,arbiter)
    (out/"timeline.jsonl").write_bytes(encode_rows(trace+events))
    (out/"forecast.tsv").write_bytes(tsv(list(forecast(app))))
    stats = dict(shift_ns=checkpoints,geometry=geometry_check(),ethernet_runs=len(eth),app_runs=len(app))
    (out/"summary.json").write_bytes(encode_rows([stats]))
    refs = [K5_DATA/v/"scores.tsv" for v in ("retrospective","prospective")]
    refs += [K5_DATA/"bench.json",LAB/"profiles/costs.json",LAB/"profiles/sim05.py",
             LAB/"profiles/workloads.py",LAB/"core/timed.py",LAB/"core/lab.py",
             LAB/"devices/timed_mac.py",LAB/"devices/mac.py",LAB/"core/clock.py",
             LAB/"devices/edma.py",LAB/"core/orion.py",LAB/"devices/services.py",
             LAB/"devices/irq.py",LAB/"dataset/k5.py",LAB/"dataset/rules.py"]
    meta = dict(schema_version="sim06-v1",k5_commit=K5,seeds=list(SEEDS),
                sources={str(p.relative_to(LAB)):fingerprint(p) for p in refs},
                code={p.name:fingerprint(p) for p in HERE.glob("*.py")},
                arbiter_sha256=fingerprint(arbiter_path) if arbiter_path else "off",
                file_hashes={p.name:fingerprint(p) for p in out.iterdir()},
                units={"_ns":"ns","_bytes":"B","_Bps":"B/s","cpu_ms_MiB":"ms/MiB",
                       "irq_MiB":"modeled actions/MiB","_pct":"percent"},
                semantics={"drops":"refused TX/RX or SATA demand",
                           "tx_descriptors":"reclaimed descriptors at callback exit",
                           "status":"success requires full simulated MAC drain and no drops",
                           "app":"fixed horizon; any incomplete response censored"})
    (out/"manifest.json").write_bytes(encode_rows([meta]))
    return meta


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--arbiter",type=Path,help="trusted local SATA-06 arbiter module")
    args = cli.parse_args()
    print(encode(generate(args.out,args.arbiter)))
