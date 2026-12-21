# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only comparison against SYS-01 combined-v1. No scheduling, fitting or selection.

Run from qk01. See test_validation for executable sample contracts. The plan
and export have independent external SHA256 pins. Their upstream approvals
and raw evidence require separate review. An invalid batch fails as a whole.
"""
import argparse
from itertools import product
import json
from pathlib import Path
import re

from .verify_combined import ARMS, CONTEXTS, GRID, PHASES, PRIMARY, balance, key, read, require

PLAN_PIN = "77635142fa6c7a4e97419eb41636a6db8957c23b812711946cfe67b50e6c613a"
ALTERNATIVES = "d260f834a8b062ddfa8254d09489a07a247ef18d90a153e8d3d206a5de249bfd"
EVIDENCE = Path(__file__).resolve().parents[5]/"wiki/docs/testing/evidence/eth06"
PROFILES = ("central", "null", "high")
SIZES = [8*2**20]*6+[2**20]
CHECKS = ("complete", "integrity", "coverage", "clock", "guard", "postflight", "cleanup")
HASHES = ("kernel", "root", "boot", "workload", "client", "guard", "services", "smb", "runner")
SCHEMA = "sys01-validation-v1"


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names), "object fields")


def digest(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
            and value != "0"*64, "digest")


def integer(value, low=0, high=2**63-1):
    require(type(value) is int and low <= value <= high, "integer range")
    return value


def decode(raw):
    def unique(items):
        obj = dict(items)
        require(len(items) == len(obj), "duplicate JSON key")
        return obj
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: require(False, "non-finite field"))


def load_grid(path):
    grid = {}
    for line in read(path, GRID).splitlines():
        row = json.loads(line)
        slot = key(row), row["arm"], row["phase"]
        require(slot not in grid, "duplicate prediction")
        balance(row["result"])
        grid[slot] = row["result"]
    require(len(grid) == 9216 and set(grid) == set(product(CONTEXTS, ARMS, PHASES)),
            "incomplete predictions")
    return grid


def quantiles(seq):
    a = sorted(seq)
    return [a[(len(a)*p-1)//100] for p in (10,50,90)]


def errors(observed, predictions):
    """Signed errors use the predicted value as reference. No best-phase match."""
    band = quantiles(predictions)
    center = band[1]
    return dict(observed=observed, forecast=band, error=observed-center,
                outside_envelope=observed-min(max(observed,min(predictions)),max(predictions)),
                error_range=[observed-max(predictions),observed-min(predictions)])


def metrics(row):
    # A missing CPU bracket must stay absent. End at the seventh completion;
    # neither TCP close nor post-verification belongs in this duration.
    sink = row["sink_ns"]
    require(type(sink) is list and len(sink) == 7 and
            all(integer(a,1) < integer(b,1) for a,b in zip(sink,sink[1:])), "sink order")
    gaps = [b-a for a,b in zip(sink,sink[1:])]
    values = dict(elapsed_ns=sink[-1], rate_MiB_s=round(49e9/sink[-1],8),
                  first_ns=sink[0], max_gap_ns=max(gaps), gap45_ns=gaps[3])
    if sink[-1] >= 4_000_000_000:
        values["smb_4s_MiB"] = sum(size >> 20 for size,t in zip(SIZES,sink) if t<=4_000_000_000)
    if row["cpu"] is not None:
        cpu = row["cpu"]
        fields(cpu, ("busy_ns","worker_ns","uncertainty_ns","same_interval"))
        require(cpu["same_interval"] is True, "different CPU horizon")
        busy = integer(cpu["busy_ns"],1)
        worker = integer(cpu["worker_ns"],1)
        bound = integer(cpu["uncertainty_ns"],0,sink[-1])
        require(worker <= busy+bound and busy <= sink[-1]+bound and worker <= sink[-1]+bound,
                "CPU balance outside uncertainty")
        values.update(busy_ns=busy,worker_ns=worker,busy_ns_per_MiB=round(busy/49),
                      worker_ns_per_MiB=round(worker/49))
    return values


COMPARABLE = {"elapsed_ns","rate_MiB_s","first_ns","max_gap_ns","gap45_ns",
              "smb_4s_MiB","busy_ns","worker_ns","busy_ns_per_MiB","worker_ns_per_MiB"}


def contrast(left,right):
    return dict(speed_pct=100*(left["elapsed_ns"]/right["elapsed_ns"]-1),
                **{k:right[k]-left[k] for k in sorted(left.keys() & right.keys() & COMPARABLE)})


def score(values, candidates):
    return {k:errors(v,[r[k] for r in candidates]) for k,v in values.items()}


def phases(row):
    return PHASES if row["phase"] is None else [row["phase"]]


def config(plan):
    fields(plan, ("schema","origin","mode","grid_sha256","forecast_plan_sha256","fit_allowed",
                  "context","sequence","pairs","qualification_sha256","aa_sha256","profile"))
    require(plan["schema"] == SCHEMA and plan["grid_sha256"] == GRID and
            plan["forecast_plan_sha256"] == PLAN_PIN and plan["fit_allowed"] is False,
            "prediction lineage")
    require(plan["origin"] in ("new-physical","synthetic") and plan["mode"] in ("get-off","tx-diag"),
            "source or mode")
    require(plan["profile"] == "H3-S1-RAM-49-MiB-4s-1s", "workload")
    digest(plan["qualification_sha256"])
    ctx = plan["context"]
    fields(ctx, ("nfs","dashboard","disk","pressure"))
    require(type(ctx["dashboard"]) is bool and type(ctx["pressure"]) is bool and
            ctx["nfs"] == "solo" and ctx["disk"] == "spinning", "unqualified context")
    require(not ctx["pressure"] or plan["origin"]=="synthetic",
            "pressure is a synthetic workload hypothesis only")
    # No standby or NFS hardware admission implied by simulated cases.
    sequence = plan["sequence"]
    require(type(sequence) is list and sequence, "empty acquisition")
    by_id, identities = {}, {}
    for item in sequence:
        fields(item, ("id","arm","pins"))
        tag, arm, pins = item["id"], item["arm"], item["pins"]
        require(type(tag) is str and re.fullmatch("[A-Za-z0-9_-]{1,64}",tag)
                and tag not in by_id and arm in ARMS, "planned identity")
        by_id[tag] = item
        fields(pins, HASHES)
        for k,v in pins.items():
            digest(v)
            # One boot per block. Direct and reuse change only the SMB overlay.
            # Guard and services may change independently on the same image.
            factor = {"guard":arm[2], "services":arm[3], "smb":arm[:2]}.get(k)
            require(identities.setdefault((k,factor),v) == v, "profile drift")
    for k in ("guard","services","smb"):
        versions = [v for (name,_),v in identities.items() if name==k]
        require(len(set(versions))==len(versions), "unchanged variant pin")
    require(type(plan["pairs"]) is list, "pairs")
    multiarms = len({i["arm"] for i in sequence})>1
    if plan["mode"] == "get-off" and multiarms:
        digest(plan["aa_sha256"])
    elif plan["aa_sha256"] is not None:
        digest(plan["aa_sha256"])
    used = set()
    for pair in plan["pairs"]:
        require(type(pair) is list and len(pair)==2 and all(type(i) is str and i in by_id for i in pair)
                and pair[0]!=pair[1] and not used.intersection(pair), "invalid or overlapping pair")
        used.update(pair)
    require(not used or used == set(by_id), "unpaired records")
    if multiarms:
        require(used, "unordered cross-arm contrast")
    return ctx["nfs"],ctx["dashboard"],ctx["disk"],ctx["pressure"]


def check_rows(plan, data):
    fields(data, ("schema","origin","mode","plan_sha256","rows","checks","manifest_sha256"))
    require(all(data[k]==plan[k] for k in ("schema","origin","mode")), "wrong batch")
    digest(data["manifest_sha256"])
    fields(data["checks"], CHECKS)
    require(all(v is True for v in data["checks"].values()), "ineligible session")
    rows = data["rows"]
    require(type(rows) is list and len(rows)==len(plan["sequence"]), "partial series")
    seen = set()
    for spec,row in zip(plan["sequence"],rows):
        common = ("id","arm","pins","source_sha256","sizes_B","phase","phase_sha256",
                  "retransmissions","verified","probe")
        fields(row, common+(("sink_ns","cpu","dashboard_trace") if plan["mode"]=="get-off" else ("tx",)))
        require(all(row[k]==v for k,v in spec.items()), "profile or order changed")
        digest(row["source_sha256"])
        require(row["source_sha256"] not in seen and row["verified"] is True, "repeat or unverified")
        seen.add(row["source_sha256"])
        require(row["sizes_B"]==SIZES and all(type(v) is int for v in row["sizes_B"]), "geometry")
        integer(row["retransmissions"],0,0)
        if row["phase"] is None:
            require(row["phase_sha256"] is None, "undocumented phase")
        else:
            require(integer(row["phase"]) in PHASES, "phase outside design")
            digest(row["phase_sha256"])
        require(row["probe"] == ("off" if plan["mode"]=="get-off" else "timed"),
                "mixed instrumentation")
    return {r["id"]:r for r in rows}


def dashboard_offset(row, enabled):
    # A cadence is an offered schedule. Actual request starts include jitter.
    # No interpolation and no change to the forecast clock after acquisition.
    trace = row["dashboard_trace"]
    if not enabled:
        require(trace is None, "unexpected dashboard requests")
        return None
    fields(trace,("period_ns","first_target_ns","starts_ns","cadence_verified","sha256",
                  "requested_minus_begin_ns","due_ns"))
    digest(trace["sha256"])
    require(integer(trace["period_ns"])==1_000_000_000 and trace["cadence_verified"] is True,
            "out of domain: dashboard requires attested 1 Hz offered schedule")
    target = integer(trace["first_target_ns"],0,999_999_999)
    starts = trace["starts_ns"]
    require(type(starts) is list and len(starts)>=3, "dashboard coverage")
    last = -1
    for t in starts:
        last = integer(t,last+1,row["sink_ns"][-1]-1)
    # The collector schedules from the command, before the client's begin
    # marker. A slow response can skip whole periods. Without actual due
    # times, a difference from an ideal train is not scheduler lateness.
    offset, due = trace["requested_minus_begin_ns"], trace["due_ns"]
    first = None if offset is None else integer(offset,-2**63,0)+target
    delays = skipped = None
    if due is not None:
        require(first is not None and type(due) is list and len(due)==len(starts),
                "dashboard schedule origin or length")
        slots = []
        for t,release in zip(starts,due):
            position, rem = divmod(integer(release,first,t)-first,trace["period_ns"])
            require(not rem and (not slots or slots[-1]<position), "dashboard release")
            slots.append(position)
        delays = [t-release for t,release in zip(starts,due)]
        skipped = [b-a-1 for a,b in zip(slots,slots[1:])]
    return dict(period_ns=trace["period_ns"], first_target_ns=target, n=len(starts),
                nominal_minus_model_ns=target-150_000_000, requested_minus_begin_ns=offset,
                first_target_minus_model_ns=None if first is None else first-150_000_000,
                first_actual_minus_model_ns=starts[0]-150_000_000,
                actual_minus_ideal_train_ns=[t-150_000_000-i*trace["period_ns"]
                                             for i,t in enumerate(starts)],
                actual_minus_target_ns=delays,skipped_between=skipped,
                phase_adjusted=False,sha256=trace["sha256"])


def get_scores(grid, context, rows, pairs):
    observed = {tag:metrics(r) for tag,r in rows.items()}
    levels, changes = [], []
    def lookup(profile,row,phase):
        return grid[context+(profile,),row["arm"],phase]
    for tag,row in rows.items():
        dashboard = dashboard_offset(row,context[1])
        predictions = {p:score(observed[tag],[lookup(p,row,i) for i in phases(row)])
                       for p in PROFILES}
        levels.append(dict(id=tag,arm=row["arm"],phase=row["phase"],dashboard=dashboard,
                           profiles=predictions,
                           cpu_uncertainty_ns=row["cpu"] and row["cpu"]["uncertainty_ns"]))
    for a,b in pairs:
        left,right = rows[a],rows[b]
        effect = contrast(observed[a],observed[b])
        predictions = {}
        for profile in PROFILES:
            def delta(i,j):
                return contrast(lookup(profile,left,i),lookup(profile,right,j))
            # The diagonal is a prediction conditional on matched phase. A
            # missing phase does not justify comparing only that diagonal.
            candidates = [delta(i,j) for i,j in product(phases(left),phases(right))]
            predictions[profile] = dict(possible_phase_count=len(candidates),
                compatible=score(effect,candidates),
                same_phase_reference=score(effect,[delta(i,i) for i in PHASES]))
        result = dict(pair=[a,b],arms=[left["arm"],right["arm"]],
                      order="AB" if list(rows).index(a)<list(rows).index(b) else "BA",
                      profiles=predictions,
                      cpu_delta_uncertainty_ns=(left["cpu"]["uncertainty_ns"]+
                                                right["cpu"]["uncertainty_ns"])
                      if left["cpu"] and right["cpu"] else None)
        if context==PRIMARY[:4] and result["arms"]==["0011","1011"]:
            result["sensitivity_only"] = alternatives(effect,left,right)
        changes.append(result)
    return dict(levels=levels,contrasts=changes)


def alternatives(effect,left,right):
    """The frozen primary and residual-v1 alternatives remain separate."""
    cases = json.loads(read(EVIDENCE/"residual-v1/reconcile.json",ALTERNATIVES))["primary"]
    results = {}
    for label,case in cases.items():
        by_phase = {r["phase"]:r for r in case["phases"]}
        candidates = []
        for i,j in product(phases(left),phases(right)):
            x,y = by_phase[i]["before"],by_phase[j]["after"]
            candidates.append(dict(speed_pct=100*(x["elapsed"]/y["elapsed"]-1),
                                   elapsed_ns=y["elapsed"]-x["elapsed"],
                                   worker_ns=y["worker"]-x["worker"]))
        results[label] = score({k:v for k,v in effect.items() if k in candidates[0]}, candidates)
    return results


CLOCK = {"wall":"CLOCK_MONOTONIC","cpu":"CLOCK_THREAD_CPUTIME_ID"}
VARIANT = {"00":"stock","10":"direct","01":"socket","11":"both"}
TX_FIELDS = ("src_mod64","dst_mod64","provider","fallback_ops","cbc","ecb","thread_id",
             "tx_start_ns","tx_end_ns","cpu_start_ns","cpu_end_ns","nested")


def missing(row, names):
    absent = {k for k in names if row[k] is None}
    reasons = row["missing_reason"]
    fields(reasons, absent)
    require(all(isinstance(v,str) and v.strip() for v in reasons.values()), "missing reason")


def nested(record, blocks, wall, cpu):
    """Nested syscall brackets partition TX, never increase the parent total."""
    calls = record["nested"]
    if calls is None:
        return None
    require(type(calls) is list and 0<len(calls)<=276 and None not in (wall,cpu), "syscall scope")
    t, c = record["tx_start_ns"], record["cpu_start_ns"]
    by_op = {}
    valid = True
    for call in calls:
        fields(call, ("op","start_ns","end_ns","cpu_start_ns","cpu_end_ns"))
        op = call["op"]
        require(op in ("sendmsg","recv","recvmsg"), "unknown syscall")
        w0 = integer(call["start_ns"],t)
        t = integer(call["end_ns"],w0,record["tx_end_ns"])
        c0 = integer(call["cpu_start_ns"],c)
        c = integer(call["cpu_end_ns"],c0,record["cpu_end_ns"])
        bucket = by_op.setdefault(op,dict(calls=0,wall_ns=0,cpu_ns=0))
        bucket["calls"] += 1
        bucket["wall_ns"] += t-w0
        bucket["cpu_ns"] += c-c0
        valid &= t-w0 >= c-c0
    rest_wall = wall-sum(x["wall_ns"] for x in by_op.values())
    rest_cpu = cpu-sum(x["cpu_ns"] for x in by_op.values())
    valid &= rest_wall>=rest_cpu
    sends = by_op.get("sendmsg",{}).get("calls",0)
    complete = (record["provider"]=="marvell" and sends==blocks and len(calls)==2*blocks
                and all((s["op"]=="sendmsg")==(i%2==0) for i,s in enumerate(calls)))
    for value in by_op.values():
        value["residual_ns"] = value["wall_ns"]-value["cpu_ns"] if valid else None
    return dict(observed=by_op,expected_counts_met=complete,partition_valid=valid,
                unbracketed_wall_ns=rest_wall,unbracketed_cpu_ns=rest_cpu,
                unbracketed_residual_ns=rest_wall-rest_cpu if valid else None)


def diagnostic(trace):
    """Independent reducer for B1 sys01-s1-diag-v1; never scores the GET."""
    fields(trace,("schema","mode","variant","session_id","probe_sha256","observer_cost","clock","records"))
    require(trace["schema"]=="sys01-s1-diag-v1" and trace["mode"]=="diagnostic" and
            trace["variant"] in VARIANT.values() and trace["clock"]==CLOCK and
            type(trace["session_id"]) is str and re.fullmatch("[a-zA-Z0-9_-]{1,64}",trace["session_id"]),
            "diagnostic identity")
    digest(trace["probe_sha256"])
    cost = trace["observer_cost"]
    fields(cost,("wall_ns","cpu_ns","sha256","missing_reason"))
    missing(cost,("wall_ns","cpu_ns","sha256"))
    if cost["sha256"] is not None:
        digest(cost["sha256"])
    for k in ("wall_ns","cpu_ns"):
        if cost[k] is not None:
            integer(cost[k])
            require(cost["sha256"] is not None, "observer control missing")
    rows = trace["records"]
    require(type(rows) is list and len(rows)==7, "TX coverage")
    clocks = {}
    records = []
    provider = True
    for seq,(r,size) in enumerate(zip(rows,SIZES),1):
        fields(r,TX_FIELDS+("seq","offset_B","file_B","message_B","missing_reason"))
        missing(r,TX_FIELDS)
        require(tuple(integer(r[k]) for k in ("seq","offset_B","file_B","message_B")) ==
                (seq,(seq-1)*SIZES[0],size,size+80), "READ binding")
        for k in ("src_mod64","dst_mod64"):
            if r[k] is not None:
                integer(r[k],0,63)
        blocks = 69 if seq<7 else 9
        require(r["provider"] in ("marvell","nettle",None), "provider")
        for k in ("cbc","ecb","fallback_ops"):
            hardware = 0 if k=="fallback_ops" else blocks
            fallback = int(k=="fallback_ops")
            expected = {"marvell":(hardware,), "nettle":(fallback,), None:(hardware,fallback)}
            if r[k] is not None:
                require(integer(r[k]) in expected[r["provider"]], "accounting")
            provider &= r["provider"]=="marvell" and r[k]==hardware
        if r["provider"] is None:
            counts = [r[k] for k in ("cbc","ecb","fallback_ops")]
            require(any(all(v is None or v==e for v,e in zip(counts,expected))
                        for expected in ((blocks,blocks,0),(0,0,1))), "inconsistent counts")
        thread = r["thread_id"]
        require(thread is None or (type(thread) is str and re.fullmatch("[a-zA-Z0-9_-]{1,64}",thread)),
                "thread alias")
        spans = []
        for field in ("tx","cpu"):
            start,end = (r[field+suffix] for suffix in ("_start_ns","_end_ns"))
            clock_key = (thread,field)
            previous = clocks.get(clock_key,0) if thread is not None else 0
            for value in (start,end):
                if value is not None:
                    previous = integer(value,previous)
            clocks[clock_key] = previous
            spans.append(None if None in (start,end) else end-start)
        wall,cpu = spans
        require(thread is not None or (r["cpu_start_ns"] is None and r["cpu_end_ns"] is None),
                "unbound thread CPU")
        gap = wall-cpu if None not in spans and wall>=cpu else None
        records.append(dict(seq=seq,file_B=size,provider=r["provider"],cbc=r["cbc"],ecb=r["ecb"],
                            fallback_ops=r["fallback_ops"],wall_ns=wall,cpu_ns=cpu,residual_ns=gap,
                            src_mod64=r["src_mod64"],dst_mod64=r["dst_mod64"],
                            missing=sorted(r["missing_reason"]),nested=nested(r,2*blocks,wall,cpu)))
    # Serial interpretation requires proof of a single worker, all fields
    # present, Marvell selected, and valid spans. No overhead subtraction.
    one_thread = len({r["thread_id"] for r in rows})==1 and rows[0]["thread_id"] is not None
    comparable = provider and one_thread and all(r["residual_ns"] is not None and
        r["cpu_ns"]>0 and None not in (r["src_mod64"],r["dst_mod64"]) for r in records)
    totals = None
    if comparable:
        totals = {k:sum(r[k] for r in records) for k in ("wall_ns","cpu_ns","residual_ns")}
    return dict(id=trace["session_id"],variant=trace["variant"],probe_sha256=trace["probe_sha256"],
                records=records,provider_complete=provider,one_thread=one_thread,serial_totals=totals,
                observer_cost={k:cost[k] for k in ("wall_ns","cpu_ns","sha256")},
                adjusted=False,fit_allowed=False,cost_evidence=False)


def tx_report(rows,pairs):
    levels = {}
    for tag,row in rows.items():
        diag = diagnostic(row["tx"])
        require(diag["id"]==tag and diag["variant"]==VARIANT[row["arm"][:2]] and
                diag["probe_sha256"]==row["pins"]["smb"], "diagnostic pin")
        levels[tag] = diag
    changes = []
    for a,b in pairs:
        left,right = levels[a],levels[b]
        x,y = left["serial_totals"],right["serial_totals"]
        aligned = all(i[k]==j[k] and i[k] is not None
                      for i,j in zip(left["records"],right["records"])
                      for k in ("src_mod64","dst_mod64"))
        delta = {k:y[k]-x[k] for k in x} if aligned and x and y else None
        changes.append(dict(pair=[a,b],aligned=aligned,diagnostic_delta_ns=delta))
    anchors = json.loads(read(EVIDENCE/"combined-v1/plan.json",PLAN_PIN))["anchors"]
    delay = sum(anchors[k][1]-anchors[k][0] for k in ["tx8"]*6+["tx1"])
    for diag in levels.values():
        totals = diag["serial_totals"]
        diag["raw_minus_assumed_residual_ns"] = totals["residual_ns"]-delay if totals else None
    return dict(diagnostics=levels,contrasts=changes,cost_evidence=False,
                assumed_serial_residual_ns=delay)


def validate(grid_path, plan_path, export_path, plan_pin, export_pin):
    """Check pins before consuming rows; a partial series is never scored."""
    digest(plan_pin)
    digest(export_pin)
    plan = decode(read(plan_path,plan_pin))
    ctx = config(plan)
    data = decode(read(export_path,export_pin))
    rows = check_rows(plan,data)
    require(data["plan_sha256"]==plan_pin, "not the declared plan")
    grid = load_grid(grid_path)
    if plan["mode"]=="get-off":
        report = get_scores(grid,ctx,rows,plan["pairs"])
    else:
        report = tx_report(rows,plan["pairs"])
    return dict(schema=SCHEMA, origin=plan["origin"], mode=plan["mode"],
                fit_allowed=False, promotion=False, primary="central",
                forecast_plan_sha256=PLAN_PIN, qualification_sha256=plan["qualification_sha256"],
                aa_sha256=plan["aa_sha256"],
                profile=plan["profile"], context=plan["context"],
                grid_sha256=GRID, grid_rows=len(grid), plan_sha256=plan_pin,
                export_sha256=export_pin, manifest_sha256=data["manifest_sha256"],
                sign="observed minus predicted rank p50; ordered pairs second minus first",
                phase="null: all phases; unknown pair: Cartesian product, unweighted",
                **report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("grid","plan","export"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--plan-sha256",required=True)
    parser.add_argument("--export-sha256",required=True)
    args = parser.parse_args()
    try:
        result = validate(args.grid,args.plan,args.export,args.plan_sha256,args.export_sha256)
    except (ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
