"""Descriptive analysis of immutable training and validation artifacts only."""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
PINS = {
    "train.jsonl": "d0b1818ee6f8e369352ca6b8d8baec9044f8dc9093854f6345576d94d3946f8a",
    "validation.jsonl": "1e5e9b014abd391f7d30651da2c0d227c528e400066e7d0eeb47051c7b7fb1f7",
    "model.json": "8eea7da6338024dfe284369d92d4f22cdd9cbeccbf59eac77e3e91cbaa3d1e9a",
}
PARTS = ("train", "validation")
STAGES = ("c2", "c1", "r4")
FEATURES = ("tx", "rx", "rx_permille", "irq_eth", "irq_sata", "polls",
            "max_holes", "alloc_errors")
VIEWS = {"full": FEATURES, "reduced": FEATURES[:5]}
CONFIDENCES = (0, 10, 25, 50, 55, 60, 65, 66, 67, 75, 90, 100)
MARGINS = (0, .01, .05, .1, .25, .5, 1, 2, 5)


def checked(root, name):
    if name not in PINS:
        raise ValueError("unapproved input")
    path = root / name
    if path.is_symlink():
        raise ValueError("symlink not permitted")
    data = path.read_bytes()
    if sha256(data).hexdigest() != PINS[name]:
        raise ValueError("digest mismatch: "+name)
    return data


def inputs(root):
    model = json.loads(checked(HERE.parent/"results", "model.json"))
    if model["fixed"] != "c2":
        raise ValueError("unexpected fixed build")
    result = {}
    for part in PARTS:
        rows = [json.loads(line) for line in checked(root, part+".jsonl").splitlines()]
        for r in rows:
            if r["cfg"]["split"] != part or not r["features"] or set(r["runs"]) != set(STAGES):
                raise ValueError("ineligible row")
            reference = r["runs"]["c2"]
            for arm in r["runs"].values():
                # Raw margins may remove only the latency constraint.
                if (arm["status"] != "success" or arm["drops"] or arm["map_errors"] or arm["holes"]
                        or arm["completed"] != reference["demand"] or any(arm["unmet"].values())
                        or any(not x.startswith("late_") for x in arm["reasons"])):
                    raise ValueError("not a complete equivalent-work contrast")
            if reference["reasons"]:
                raise ValueError("unavailable reference")
        result[part] = rows
    return model, result


def group(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    return groups


def good(row, stage):
    return not row["runs"][stage]["reasons"]


def saved(row, stage):
    ref = row["runs"]["c2"]["cpu_ns"]
    return Fraction(100*(ref-row["runs"][stage]["cpu_ns"]), ref)


def oracle(rows, strict):
    """Retrospective best *common* action, no predictor training."""
    eligible = [s for s in STAGES if not strict or all(good(r,s) for r in rows)]
    return max(eligible, key=lambda s: sum(saved(r, s) for r in rows))


def margin(row, strict=True):
    return saved(row, oracle([row], strict))


def quantiles(values):
    seq = sorted(values)
    return {"p"+str(p):seq[(p*len(seq)-1)//100] for p in (25,50,75,90,95,99,100)}


def margins(rows):
    for strict in (False, True):
        seq = [margin(r,strict) for r in rows]
        choices = [oracle([r], strict) for r in rows]
        ns = [r["runs"]["c2"]["cpu_ns"]-r["runs"][s]["cpu_ns"]
              for r,s in zip(rows, choices, strict=True)]
        yield dict(rule="constrained" if strict else "raw", n=len(seq), mean_pct=mean(seq),
                   saved_ns=sum(ns), ratio_of_sums_pct=100*sum(ns)/sum(r["runs"]["c2"]["cpu_ns"] for r in rows),
                   median_ns=quantiles(ns)["p50"], max_ns=max(ns),
                   violating_best=sum(not good(r,s) for r,s in zip(rows, choices, strict=True)),
                   **quantiles(seq), **{"above_"+str(t):sum(x > Fraction(str(t)) for x in seq)
                                        for t in MARGINS})


def hindsight(rows):
    """Descriptive margin sensitivity. Never a deployable decision."""
    options = [(oracle([r], True), margin(r)) for r in rows]
    for threshold in MARGINS:
        above = [(stage, gain) for stage, gain in options if gain > Fraction(str(threshold))]
        selected = sum(gain for _,gain in above)
        yield dict(threshold_pct=threshold, n=len(rows), active=len(above),
                   coverage_pct=100*len(above)/len(rows), saved_pct=selected/len(rows),
                   saved_active_pct=selected/len(above) if above else None,
                   winners=json.dumps(Counter(stage for stage,_ in above),sort_keys=True))


def vector(row, keys):
    return tuple(row["features"][k] for k in keys)


def support(train, validation):
    for name, keys in list(VIEWS.items()) + [(k,(k,)) for k in FEATURES]:
        past = {vector(r,keys) for r in train}
        future = [vector(r,keys) for r in validation]
        limits = [(min(seq), max(seq)) for seq in zip(*past)]
        outside = sum(any(x < lo or x > hi for x,(lo,hi) in zip(v,limits)) for v in future)
        yield dict(view=name, distinct_train=len(past), distinct_validation=len(set(future)),
                   overlap=len(past & set(future)), validation_n=len(future),
                   matched_rows=sum(v in past for v in future), outside_ranges=outside)


def buckets(rows, keys):
    for x, cases in sorted(group(rows, lambda r:vector(r,keys)).items()):
        winner = oracle(cases, True)
        raw = oracle(cases, False)
        yield dict(x=json.dumps(x,separators=(",",":")), n=len(cases), weight_pct=100*len(cases)/len(rows),
                   unique_traces=len({r["trace_hash"] for r in cases}), constrained=winner,
                   bound_pct=mean(saved(r,winner) for r in cases), raw=raw,
                   raw_bound_pct=mean(saved(r,raw) for r in cases),
                   oracle_pct=mean(margin(r) for r in cases),
                   strict_above_1=sum(margin(r)>1 for r in cases),
                   conflicting_winners=len({oracle([r], True) for r in cases})>1)


def bound(rows, cells):
    return dict(n=len(rows), buckets=len(cells), ambiguous=sum(b["conflicting_winners"] for b in cells),
                constrained_pct=sum(b["bound_pct"]*b["n"] for b in cells)/len(rows),
                raw_pct=sum(b["raw_bound_pct"]*b["n"] for b in cells)/len(rows),
                equal_bucket_pct=mean(b["bound_pct"] for b in cells))


def leaf(node, x):
    path = ""
    while "key" in node:
        left = x[node["key"]] <= node["cut"]
        path += "L" if left else "R"
        node = node["left" if left else "right"]
    return path or "root", node


def votes(model, name, x):
    if name == "forest":
        c = Counter(leaf(t,x)[1]["vote"] for t in model[name])
        path = "forest"
    else:
        path, node = leaf(model[name], x)
        c = Counter(node["labels"])
    m = max(c.values())
    modes = [k for k,n in c.items() if n==m]
    vote = modes[0] if len(modes)==1 else "tie"
    return path, vote, c["tie"], c["c1"], c["r4"], c["c2"]


def actions(rows, predictions, threshold, mode):
    # Decisions use the frozen predictions only. No fallback on a violation.
    choices = []
    for _,vote,ties,c1,r4,c2 in predictions:
        active = vote != "tie" and 100*max(ties,c1,r4,c2) >= threshold*(ties+c1+r4+c2)
        if active:
            stage = vote
        elif mode == "policy":
            stage = "c2"
        else:
            stage = mode
        choices.append(stage)
    pairs = list(zip(rows, choices, strict=True))
    valid = [saved(r,s) for r,s in pairs if good(r,s)]
    raw = [saved(r,s) for r,s in pairs]
    return dict(n=len(rows), changed=sum(s!="c2" for s in choices),
                abstained=sum(s=="c2" for s in choices),
                coverage_pct=100*sum(s!="c2" for s in choices)/len(rows),
                violations=len(rows)-len(valid), raw_pct=mean(raw),
                valid_pairs=len(valid), saved_pct=mean(valid) if valid else None,
                wins=sum(v>0 for v in valid), regressions=sum(v<0 for v in valid),
                worst_pct=min(valid,default=None), raw_worst_pct=min(raw))


def confidence(rows, predictions):
    for key, pairs in group(zip(rows,predictions,strict=True), lambda p:p[1]).items():
        path, vote, ties, c1, r4, c2 = key
        cases = [r for r,_ in pairs]
        yield dict(path=path, vote=vote, tie_votes=ties, c1_votes=c1, r4_votes=r4, c2_votes=c2,
                   share_pct=100*max(ties,c1,r4,c2)/(ties+c1+r4+c2), n=len(cases),
                   unique_traces=len({r["trace_hash"] for r in cases}),
                   prediction_matches_label=sum(vote == (oracle([r],True) if margin(r)>1 else "tie")
                                                for r in cases),
                   better_than_one=sum(margin(r)>1 for r in cases),
                   oracle_pct=mean(margin(r) for r in cases))


def conditions(rows, predictions):
    pairs = list(zip(rows,predictions,strict=True))
    for label in ("family","profile","mask_pct","condition","phase_ns","joint"):
        def key(pair):
            cfg = pair[0]["cfg"]
            parts = (cfg["family"],cfg["profile"],cfg["phase_ns"],cfg["condition"])
            return json.dumps(parts if label=="joint" else cfg[label], separators=(",",":"))
        for value, items in sorted(group(pairs,key).items()):
            cases, pred = zip(*items)
            weight = len(items)/len(rows)
            oracle_pct = mean(margin(r) for r in cases)
            summary = actions(cases,pred,0,"policy")
            yield dict(axis=label, value=value, weight_pct=100*weight,
                       unique_traces=len({r["trace_hash"] for r in cases}),
                       oracle_pct=oracle_pct, raw_oracle_pct=mean(margin(r,False) for r in cases),
                       contribution_pp=oracle_pct*weight, **summary)


def write(path, records):
    with path.open("x") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in records:
            writer.writerow({k:"NA" if v is None else round(float(v),8)
                             if isinstance(v,(Fraction,float)) else v for k,v in row.items()})


def analyze(root, out):
    model, data = inputs(root)
    tables = defaultdict(list)
    tables["support"] = list(support(data["train"], data["validation"]))
    # The complete and reduced validation vectors are outside training support.
    # No matched conditional estimate can be extrapolated from unmatched cells.
    if any(row["matched_rows"] for row in tables["support"] if row["view"] in VIEWS):
        raise ValueError("revisit exact support conclusion")
    for part, rows in data.items():
        def emit(table, seq, **info):
            tables[table].extend(dict(split=part, **info, **row) for row in seq)
        emit("margins", margins(rows))
        emit("hindsight", hindsight(rows))
        for name, keys in VIEWS.items():
            cells = list(buckets(rows, keys))
            emit("buckets",cells, view=name)
            emit("bounds",[bound(rows,cells)],view=name)
        for name in ("tree","reduced","forest"):
            predictions = [votes(model,name,r["features"]) for r in rows]
            emit("confidence", confidence(rows,predictions), model=name)
            for threshold in CONFIDENCES:
                emit("curves",[actions(rows,predictions,threshold,"policy")],
                     model=name, threshold_pct=threshold, fallback="c2")
            for forced in ("c1","r4"):
                emit("curves",[actions(rows,predictions,0,forced)],
                     model=name,threshold_pct=0,fallback=forced)
            if name=="tree":
                emit("conditions",conditions(rows,predictions))
    out.mkdir(parents=True,exist_ok=False)
    for name, rows in tables.items():
        write(out/(name+".tsv"), rows)
    manifest = dict(inputs=PINS, code=sha256(Path(__file__).read_bytes()).hexdigest(),
                    outputs={name+".tsv":sha256((out/(name+".tsv")).read_bytes()).hexdigest()
                             for name in tables})
    (out/"manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    cli.add_argument("output",type=Path)
    args = cli.parse_args()
    analyze(args.input,args.output)
