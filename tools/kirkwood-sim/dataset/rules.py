"""Portable subset of JSON Schema used by v1 and the cross-record checks."""

from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return sha256(encode(data).encode()).hexdigest()


def unique(items):
    result = {}
    for key, value in items:
        check(key not in result, f"duplicate key {key}")
        result[key] = value
    return result


def decode(text):
    return json.loads(text, object_pairs_hook=unique)


SCHEMA = (Path(__file__).resolve().parents[1] / "schemas/v1.json").read_bytes()
DEFS = decode(SCHEMA)["$defs"]
TABLES = ("scenarios", "configs", "runs", "windows", "decisions", "outcomes")
TYPES = {str: "string", bool: "boolean", int: "integer", float: "number",
         list: "array", dict: "object", type(None): "null"}


def schema(value, rule, path):
    if "$ref" in rule:
        rule = DEFS[rule["$ref"].split("/")[-1]]
    kind = TYPES.get(type(value))
    if "type" in rule:
        allowed = rule["type"]
        if isinstance(allowed, str):
            allowed = [allowed]
        check(kind in allowed or (kind == "integer" and "number" in allowed), path)
    if "enum" in rule:
        check(value in rule["enum"], path)
    if "const" in rule:
        check(encode(value) == encode(rule["const"]), path)
    if kind == "object":
        for key in rule.get("required", ()):
            check(key in value, f"missing {path}.{key}")
        for key, item in value.items():
            field = rule.get("properties", {}).get(key, rule.get("additionalProperties", True))
            check(field is not False, f"unexpected {path}.{key}")
            if field is not True:
                schema(item, field, f"{path}.{key}")
    elif kind == "array":
        check(len(value) >= rule.get("minItems", 0), path)
        if "items" in rule:
            for item in value:
                schema(item, rule["items"], path)
    elif kind == "string":
        check(len(value) >= rule.get("minLength", 0), path)
        if "pattern" in rule:
            check(re.search(rule["pattern"], value), path)
    elif kind in ("integer", "number"):
        check(rule.get("minimum", value) <= value <= rule.get("maximum", value), path)
        if "exclusiveMinimum" in rule:
            check(value > rule["exclusiveMinimum"], path)


def canonical_id(row, *excluded):
    return digest({k: v for k, v in row.items() if k not in excluded})


def pair(run):
    return digest({k: run[k] for k in ("scenario_id", "source_kind", "calibration_id",
                                       "replica", "assumptions")})


def identity(run):
    return canonical_id(run, "run_id", "coverage_ns", "status", "split", "failure_origin",
                        "stop_reason")


def family_split(family):
    # Stable as unrelated families arrive. Physical sessions use a frozen explicit plan.
    bucket = int(digest(family), 16) % 10
    return "test" if bucket == 9 else "validation" if bucket == 8 else "train"


def indexed(rows, key):
    return unique((row[key], row) for row in rows)


def grouped(rows):
    by_run = defaultdict(list)
    for row in rows:
        by_run[row["run_id"]].append(row)
    return by_run


def check_splits(runs, scenarios):
    seen = {}
    for rid, run in runs.items():
        scenario = scenarios[run["scenario_id"]]
        for field in ("family_id", "trace_hash", "session_id"):
            value = scenario.get(field, run.get(field))
            if value is not None:
                check(seen.setdefault((field, value), run["split"]) == run["split"],
                      f"split leakage via {field}")
        external = (run["source_kind"] == "physical" and run["assumptions"].get("source")
                    and "window" in run["assumptions"])
        check(bool(run["formula_version"]) == bool(run["source_run_ids"] or external),
              "formula provenance")
        for parent in run["source_run_ids"]:
            check(parent in runs and parent != rid, "missing source run")
            check(runs[parent]["split"] == run["split"], "split leakage via source run")


def counter_delta(before, after, *, width=None, wraps=None, proof=None):
    """Call only for cumulative counters, never for Linux unhandled."""
    check(type(before) is type(after) is int and min(before, after) >= 0, "invalid snapshot")
    check(width is None or type(width) is int, "invalid width")
    check(wraps is None or type(wraps) is int, "invalid wraps")
    if width is not None:
        check(1 <= width <= 64 and max(before, after) < 1 << width, "counter width")
    if wraps:
        check(width and proof and wraps > 0, "unproved wrap")
    delta = after - before + ((wraps << width) if wraps else 0)
    check(delta >= 0, "counter regression")
    return delta


def check_window(window):
    raw, den, metrics, samples = (window[k] for k in
                                 ("raw_deltas", "denominators", "metrics", "sample_counts"))
    missing = window["missing_reasons"]
    for fields in (raw, den, metrics, samples):
        for name, value in fields.items():
            check(value is not None or missing.get(name), f"unexplained missing {name}")
    check(not any(k.endswith("unhandled") for k in raw), "unhandled is not cumulative")
    for name, value in raw.items():
        check(value is None or type(value) is int, f"fractional counter {name}")
    for name, evidence in window.get("counter_evidence", {}).items():
        check(counter_delta(**evidence) == raw.get(name), f"wrong delta {name}")
    for name, value in metrics.items():
        p = re.fullmatch(r"(.+)_p(?:95|99)_ns", name)
        if p and value is not None:
            count = samples.get(p[1], samples.get(name))
            check(window["percentile_method"] and (count or (count is None and missing.get(p[1]))),
                  f"percentile method or sample count {name}")
        if name.startswith(("cpu_", "throughput_", "latency_")):
            check(name in ("cpu_ns", "cpu_ms_MiB", "throughput_Bps", "latency_ns"),
                  f"unexpected unit {name}")
        if re.search(r"_p(?:95|99)($|_)", name):
            check(p, f"unexpected percentile unit {name}")
    if metrics.get("fairness") is not None:
        check(metrics["fairness"] <= 1, "fairness")
    cpu = metrics.get("cpu_ns")
    if cpu is not None:
        start, end = window["start_ns"], window["end_ns"]
        if start is not None:
            check(cpu <= end - start, "CPU over one core")
        parts = [raw.get(f"cpu_{k}_ns") for k in ("irq", "napi", "deferred", "task")]
        if None not in parts:
            check(sum(parts) == cpu, "CPU accounting")
            if start is not None and raw.get("cpu_idle_ns") is not None:
                check(cpu + raw["cpu_idle_ns"] == end - start, "unaccounted CPU time")
    if metrics.get("cpu_ms_MiB") is not None:
        check(cpu is not None and den.get("useful_bytes") and window["start_ns"] is not None,
              "CPU/MiB denominator")
        span = window["end_ns"] - window["start_ns"]
        check("unmatched_intervals" not in window["flags"] and
              all(den.get(k, span) == span for k in ("cpu_ns", "client_ns", "counter_ns")),
              "CPU/MiB interval")
        expected = cpu / 1e6 / (den["useful_bytes"] / 1048576)
        check(math.isclose(metrics["cpu_ms_MiB"], expected, rel_tol=1e-6), "CPU/MiB formula")


def check_run(run, scenario, windows, decisions, outcomes):
    if run["source_kind"] == "physical":
        check(run["session_id"], "physical session")
    if run["source_kind"] == "simulated":
        check(scenario["trace_hash"] and scenario["seed"] is not None, "trace and seed")
    if run["status"] != "success":
        check(run["stop_reason"] and run["failure_origin"], "unexplained stop")
    duration, coverage = scenario["duration_ns"], run["coverage_ns"]
    if run["source_kind"] != "physical" and duration is not None and coverage is not None:
        check(coverage <= duration, "coverage")
    by_window = indexed(windows, "window_id")
    by_decision = indexed(decisions, "decision_id")
    by_outcome = indexed(outcomes, "decision_id")
    check(set(by_outcome) == set(by_decision) | {None}, "outcome links")
    check(windows or run["status"] != "success", "missing window")
    if len(windows) == 1 and run["source_kind"] == "simulated":
        cpu = windows[0]["metrics"].get("cpu_ns")
        if cpu is not None:
            check(cpu == by_outcome[None]["cpu_ns"], "inconsistent run CPU")
        useful = windows[0]["denominators"].get("useful_bytes")
        if useful is not None:
            check(useful == by_outcome[None]["useful_bytes"], "inconsistent useful bytes")
    end = 0
    for w in sorted(windows, key=lambda row: row["start_ns"] or 0):
        start, stop = w["start_ns"], w["end_ns"]
        if start is None or stop is None:
            check(start is stop is None and len(windows) == 1 and w["missing_reasons"].get("interval"),
                  "unknown window interval")
        else:
            check(end <= start < stop, "overlap or empty window")
            check(coverage is None or stop <= coverage, "window outside coverage")
            end = stop
        check_window(w)
    for decision in decisions:
        check(run["source_kind"] == "simulated", "local decisions require simulation")
        actions = decision["available_actions"]
        check(decision["selected_action"] in actions and len(actions) == len(set(actions)), "actions")
        window = by_window.get(decision["outcome_window_id"])
        check(window and window["end_ns"] is not None, "outcome window")
        outcome = by_outcome[decision["decision_id"]]
        t, stop = decision["time_ns"], window["end_ns"]
        check(t < stop or (t == stop and outcome["censored"] and outcome["cpu_ns"] is None),
              "decision after observation")


def audit(data):
    public_summary(data)
    for table in TABLES:
        for i, row in enumerate(data[table]):
            schema(row, DEFS[table], f"{table}[{i}]")
    scenarios = indexed(data["scenarios"], "scenario_id")
    configs = indexed(data["configs"], "config_id")
    for table, field in ((scenarios, "scenario_id"), (configs, "config_id")):
        for key, row in table.items():
            check(canonical_id(row, field) == key, field)
    runs = indexed(data["runs"], "run_id")
    check(runs, "empty dataset")
    grouped_rows = [grouped(data[k]) for k in ("windows", "decisions", "outcomes")]
    for rows in grouped_rows:
        check(rows.keys() <= runs.keys(), "orphan run_id")
    for rid, run in runs.items():
        check(run["scenario_id"] in scenarios and run["config_id"] in configs, "missing parent")
        check(pair(run) == run["pair_id"] and identity(run) == rid, "run identity")
        check_run(run, scenarios[run["scenario_id"]], *(rows[rid] for rows in grouped_rows))
    check_splits(runs, scenarios)


# Defense in depth for reviewed lab summaries. This is not a general anonymizer.
PRIVATE_FIELD = re.compile(
    r"(^|_)(password|credential|secret|token|key|payload|raw_capture|pcap|machine_id|"
    r"hostname|serial|address|ip|mac_address|file_content|username|boot_id|cookie)($|_)", re.I)
PRIVATE_TEXT = re.compile(
    r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b|"
    r"\b(?:[0-9a-f]{0,4}:){3,}[0-9a-f]{0,4}\b|/(?:home|Users)/|"
    r"-----BEGIN .*KEY|://[^ /]+@|\b(?:password|token|secret)\s*=", re.I)


def public_summary(value):
    if isinstance(value, dict):
        for k, item in value.items():
            check(not PRIVATE_FIELD.search(k), "private field")
            public_summary(k)
            public_summary(item)
    elif isinstance(value, list):
        for item in value:
            public_summary(item)
    elif isinstance(value, str):
        check(not PRIVATE_TEXT.search(value), "possible private data")
