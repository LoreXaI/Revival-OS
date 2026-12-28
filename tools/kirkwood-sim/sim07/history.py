# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only published historical summaries. No model inputs, ledgers or raw sessions."""
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[3]
SIM = "tools/kirkwood-sim/"
WIKI = "wiki/docs/testing/evidence/"
SOURCES = {
    "sweep": (SIM+"examples/k5/findings.json", "b6ee5e5df9c4e04c10fc6dd718472a2052a0bf1ef188d685dc99ba7626fb61d0"),
    "validation": (SIM+"adapters/k5_ethernet/validation.tsv", "cd1ab0e3c4839e30400e9fc6104d5418d74de7ff613b99a64d1c4322c1bfbac6"),
    "k6": (SIM+"k6/sim06/SIM06.md", "7341fb4bdaa56cbeb7f621866180e1ff7fea3abb9437831b1afd2c2431981f97"),
    "guest": (WIKI+"qk01/v1/comparison.json", "72143a76a5465223e180f97824474c698fceaafb4bea8bdc2fb9e24fc3a40886"),
    "rc8": (WIKI+"qk01/rc8/errors.json", "380dcb9d82443610e5c962e6b466bd9ee150014f2a1469141cf76d65086c4874"),
    "core": (WIKI+"qk01/core-v1/results.json", "a31d714fa8766d91102cfea37a93bbd4861de3286355458cb5de58037c38eca9"),
    "val94": (WIKI+"eth06/val-94-v1/validation.json", "639fb3d715f93d9daa70b57bec56d37591032ce5a976e2824451e9b5f70781e8"),
    "score95": (WIKI+"eth06/close-95-v1/score.json", "4caa9428b20562c8ee46a61569fcee0ff166adbf150967f7e607352e06987115"),
    "decision95": (WIKI+"eth06/close-95-v1/decision.json", "2fe9837781a9a8106bd80128c95b2b01ab12bc1e3f7bc31d92eb8ae14a4cda84"),
}


def _load(name):
    path, pin = SOURCES[name]
    raw = (ROOT/path).read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError("historical extract changed: " + name)
    return json.loads(raw) if path.endswith(".json") else raw.decode("utf-8")


def _sim05():
    sweep = _load("sweep")["phase_ns_sweep"]
    changes = {key: [[a[0], b[0]] for a, b in zip(rows, rows[1:]) if a[2]*b[2] < 0]
               for key, rows in sweep.items()}
    rows = []
    for r in csv.DictReader(_load("validation").splitlines(), delimiter="\t"):
        if r["metric"] in ("irq_eth_per_s", "poll_per_s", "smb_pause_ns"):
            rows.append(dict(load=r["load"], series=int(r["series"]), rx_us=int(r["rx_usec"]),
                             metric=r["metric"], mae=float(r["mae"]), mape_pct=float(r["mape_pct"]),
                             pairs=int(r["pairs_vs_first"]), opposite=int(r["opposite"]),
                             predicted_ties=int(r["predicted_ties"]), observed_ties=int(r["observed_ties"])))
    return dict(validation=rows, synthetic_median_sign_changes_ns=changes,
                verdict="low absolute error does not guarantee correct coalescence ordering")


def _k6():
    # Deliberately use only the rounded historical table, never the K5 reserve.
    cells = {}
    for line in _load("k6").splitlines():
        if line.startswith(("| 8 |", "| Libero |")):
            offer, size, observed, k4, linear, sim, smb, nfs, _, _ = (
                s.strip() for s in line.replace(",", ".").strip("|").split("|"))
            rates = [list(map(float, s.split("/"))) for s in (smb, nfs)]
            cells.setdefault(offer, {})[size] = dict(
                observed_pause_s=float(observed),
                abs_error_s={k: round(abs(float(v)-float(observed)), 3)
                             for k, v in (("k4", k4), ("linear", linear), ("sim06", sim))},
                aggregate_MiB_s={k: round(sum(pair[i] for pair in rates), 3)
                                 for i, k in enumerate(("predicted", "observed"))})
    delta = {}
    for offer, rows in cells.items():
        d = {k: round(rows["256 KiB"]["aggregate_MiB_s"][k]-rows["8 MiB"]["aggregate_MiB_s"][k], 3)
             for k in ("predicted", "observed")}
        delta[offer] = dict(**d, opposite=d["observed"]*d["predicted"] < 0)
    return dict(rounded_cells=cells, aggregate_delta_MiB_s=delta,
                verdict="SIM-06 misses both aggregate signs and regresses on limited 8 MiB pause")


def _qk():
    guest, rc8, core = (_load(n) for n in ("guest", "rc8", "core"))
    errors = []
    for row in rc8["retrospective"]:
        pooled, directional = row["pooled"]["mae"], row["directional"]["mae"]
        errors.append(dict(direction=row["direction"], metric=row["metric"], n=row["n"],
                           pooled_mae=pooled, directional_mae=directional, worse=directional > pooled))
    return dict(guest_invariants=guest["equal_invariants"], temporal_validation=guest["temporal_validation"],
                rc8_references=errors, rc8_comparable=rc8["receipt"]["comparable"],
                synthetic_wait_ns=core["alignments"]["center"]["differences"]["cesa-software"],
                verdict="guest invariants only. RC8 compares two retrospective references")


def _val94():
    data = _load("val94")
    results = {}
    for key in ("irq", "polls"):
        values = {r["case"]: r["metrics"][key] for r in data["cases"]}
        scores = {}
        for arm in ("baseline", "point"):
            errors = [abs(m[arm]-m["actual"]) for m in values.values()]
            order = [[a, b] for a,b in combinations(values, 2)
                     if (values[a][arm]-values[b][arm])*(values[a]["actual"]-values[b]["actual"]) < 0]
            mape = mean(100*e/m["actual"] for e,m in zip(errors, values.values()))
            scores[arm] = dict(mae=mean(errors), mape_pct=mape, inversions=len(order), reversed_pairs=order)
            sealed = data["summary"][key][arm]
            if any(abs(scores[arm][k]-sealed[k]) > 1e-9 for k in ("mae", "mape_pct", "inversions")):
                raise ValueError("94 summary mismatch")
        results[key] = dict(cases=values, scores=scores)
    return dict(parent=data["parent"], metrics=results,
                verdict="lower errors on one GE0 boot, residual inversions in both counters")


def _score95():
    score, decision = _load("score95"), _load("decision95")
    valid = [i for i, r in enumerate(score["cells"], 1) if r]
    if valid != decision["accepted"] or score["fit_allowed"] or decision["fit_allowed"]:
        raise ValueError("95 exposure mismatch")
    contrasts = {}
    for metric, pairs in score["contrasts"]["rx"].items():
        contrasts[metric] = dict(
            opposite=[k for k,r in pairs.items() if r["observed"]*r["predicted"] < 0],
            zero_forecast=[k for k,r in pairs.items() if not r["predicted"]],
            worse_than_zero=score["diagnostics"]["rx"][metric]["contrasts_worse_zero"])
    return dict(accepted=valid, diagnostic=decision["diagnostic"], unstarted=decision["unstarted"],
                scope=score["scope"], original_forecast_sha256=score["original_forecast_sha256"],
                transferred_forecast_sha256=score["transferred_forecast_sha256"],
                rx=contrasts, rx_MiB_s_mae=score["diagnostics"]["rx"]["rx_MiB_s"]["cell_mae"],
                partial_smb_gap_ns={str(i): score["cells"][i-1]["smb_gap_ns"] for i in (7,8)},
                smb_contrasts=score["contrasts"]["smb"], mixed_contrasts=score["contrasts"]["mixed"],
                verdict="paced RX only for full contrasts, no joint service verdict")


def report():
    return dict(schema="sim07-history-v1", source_commit="83771aa2cf2caae6d3882467ec2d6bbd01a4a7a4",
                fit_allowed=False, independent=False, promotion=False,
                sources={k: dict(path=p, sha256=h) for k,(p,h) in SOURCES.items()},
                sim05=_sim05(), k6=_k6(), qk01=_qk(), eth06_94=_val94(), eth06_95=_score95())


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
