"""Kirkwood offline campaign v1, standard library only."""

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from .rules import (DEFS, SCHEMA, TABLES, audit, check, check_splits, counter_delta, decode,
                    digest, encode, family_split, identity, indexed, pair, public_summary, schema)
from .views import comparisons, local_rows, static_rows, units


SUPPLEMENTS = {"matrix.tsv", "timeline.jsonl"}


def lines(rows):
    return "".join(encode(row) + "\n" for row in rows).encode()


def hashes(files):
    return {name: sha256(content).hexdigest() for name, content in files.items()}


def build_manifest(data, files, **metadata):
    public_summary(metadata["source_refs"])
    plan = {run["run_id"]: run["split"] for run in data["runs"]}
    info = dict(schema_version=1, schema_hash=sha256(SCHEMA).hexdigest(),
                file_hashes=hashes(files), split_hash=digest(plan),
                tools={"generator": "dataset/v1", "comparisons": "candidate-minus-reference/v1",
                       "cpu_ms_MiB": "same-window/v1", "spread": "sum-of-ranges/v1"},
                units=units(data), clock="relative ns per run, null if unknown",
                seed_policy="explicit per trace, shared by paired runs, null if unobserved",
                **metadata)
    info["dataset_id"] = digest({k: v for k, v in info.items() if k != "generated_utc"})
    schema(info, DEFS["manifest"], "manifest")
    datetime.fromisoformat(info["generated_utc"][:-1] + "+00:00")
    return info


def record(table, fields, **auto):
    """Fill nullable, unobserved fields without inventing measurements."""
    result = dict.fromkeys(DEFS[table]["required"])
    result.update(fields)
    result.update(auto)
    return result


class Campaign:
    def __init__(self):
        self.data = {table: [] for table in TABLES}
        self._known = set()
        self._splits = None

    def _catalog(self, table, attrs):
        key = table[:-1] + "_id"
        row = record(table, attrs)
        del row[key]
        uid = digest(row)
        if uid not in self._known:
            self.data[table].append({key: uid, **row})
            self._known.add(uid)
        return uid

    def add(self, scenario, config, run, windows, outcomes, decisions=()):
        check(self._splits is None, "campaign already frozen")
        sid = self._catalog("scenarios", scenario)
        cid = self._catalog("configs", config)
        row = record("runs", dict({"assumptions": {}, "source_run_ids": []}, **run),
                     scenario_id=sid, config_id=cid)
        if row["split"] is None:
            row["split"] = family_split(scenario["family_id"])
        if row["status"] != "success" and not row["failure_origin"]:
            row["failure_origin"] = "unknown"
        row["pair_id"] = pair(row)
        rid = row["run_id"] = identity(row)
        self.data["runs"].append(row)
        for table, records in (("windows", windows), ("decisions", decisions), ("outcomes", outcomes)):
            for attrs in records:
                item = record(table, attrs, run_id=rid)
                if table == "windows":
                    for k in ("metrics", "denominators", "sample_counts", "raw_deltas", "missing_reasons"):
                        if item[k] is None:
                            item[k] = {}
                    if item["flags"] is None:
                        item["flags"] = []
                self.data[table].append(item)
        return rid

    def freeze(self):
        runs = indexed(self.data["runs"], "run_id")
        check_splits(runs, indexed(self.data["scenarios"], "scenario_id"))
        plan = {rid: r["split"] for rid, r in runs.items()}
        check(self._splits is None or self._splits == plan, "split plan changed")
        self._splits = plan
        return plan.copy()

    def write(self, path, *, git_sha, dirty, source_refs, license, generated_utc=None, supplements=None):
        self.freeze()
        # Canonicalize JSON-compatible inputs (tuples, integer histogram bins).
        data = decode(encode(self.data))
        audit(data)
        for rows in data.values():
            rows.sort(key=encode)
        files = {f"{k}.jsonl": lines(data[k]) for k in TABLES}
        files["comparisons.tsv"] = comparisons(data)
        if supplements:
            check(supplements.keys() == SUPPLEMENTS, "unknown campaign supplement")
            files.update(supplements)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest = build_manifest(data, files, git_sha=git_sha, dirty=dirty, source_refs=source_refs,
                                  license=license, generated_utc=generated_utc or now)
        dest = Path(path)
        dest.mkdir(exist_ok=True, parents=True)
        for name, content in files.items():
            (dest / name).write_bytes(content)
        (dest / "manifest.json").write_bytes(lines([manifest]))
        return manifest


def _load(path):
    src = Path(path)
    manifest = decode((src / "manifest.json").read_bytes())
    schema(manifest, DEFS["manifest"], "manifest")
    files = {name: (src / name).read_bytes() for name in
             [*(f"{k}.jsonl" for k in TABLES), "comparisons.tsv"]}
    if SUPPLEMENTS.intersection(manifest["file_hashes"]):
        files.update({name:(src/name).read_bytes() for name in sorted(SUPPLEMENTS)})
    check(hashes(files) == manifest["file_hashes"], "file hashes")
    data = {k: [decode(line) for line in files[f"{k}.jsonl"].splitlines()] for k in TABLES}
    audit(data)
    check(files["comparisons.tsv"] == comparisons(data), "comparisons")
    inputs = ("git_sha", "dirty", "source_refs", "license", "generated_utc")
    expected = build_manifest(data, files, **{k: manifest[k] for k in inputs})
    check(encode(manifest) == encode(expected), "manifest units, schema, split or dataset digest")
    return manifest, data


def validate(path):
    return _load(path)[0]


def export(path, output_dir):
    _, data = _load(path)
    files = {"static.jsonl": lines(static_rows(data)), "local.jsonl": lines(local_rows(data))}
    dest = Path(output_dir)
    dest.mkdir(exist_ok=True, parents=True)
    for name, content in files.items():
        (dest / name).write_bytes(content)
    return hashes(files)
