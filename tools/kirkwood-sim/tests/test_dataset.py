"""Generate the actual file set twice, then exercise the public reader and exporters."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from dataset import Campaign, counter_delta, export, validate
from dataset.rules import digest

META = dict(git_sha="1" * 40, dirty=False, source_refs=[{"fixture": "tests/test_dataset.py"}],
            license="GPL-3.0-or-later")
STAMP = "2026-01-01T00:00:00Z"


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def add(campaign, stage="r4", replica=0, status="success", cpu=10, *, family="burst",
        source="simulated", session=None, split="train", local=False, **extra):
    scenario = dict(family_id=family, arrival_model="fixed", workload="TX", duration_ns=100,
                    seed=replica, trace_hash=digest([family, replica]))
    run = dict(source_kind=source, session_id=session, status=status, replica=replica,
               coverage_ns=100, split=split, **extra)
    if status != "success":
        run.update(stop_reason="synthetic fixture", failure_origin="model")
    window = dict(window_id="w", start_ns=0, end_ns=100, raw_deltas={"tx_descriptors": 1},
                  denominators={"useful_bytes": 1}, sample_counts={"rx": 1},
                  percentile_method="nearest_rank",
                  metrics=dict(cpu_ns=cpu, throughput_Bps=1e7, latency_ns=4,
                               fairness=1, rx_p95_ns=4, cpu_ms_MiB=cpu/1e6*1048576))
    outcome = dict(cpu_ns=cpu, useful_bytes=1, drops=0, integrity=True,
                   progress=status != "no_progress", censored=status != "success")
    decisions, outcomes = [], [outcome]
    if local:
        decisions.append(dict(decision_id="d", time_ns=1, observable_state={"holes": 3},
                              available_actions=[16, 32, 48, 64], selected_action=32,
                              policy_id="c1", outcome_window_id="w"))
        outcomes.append(dict(outcome, decision_id="d", cpu_ns=2))
    return campaign.add(scenario, dict(driver_stage=stage), run, [window], outcomes, decisions)


class Dataset(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def test_roundtrip(self):
        def generate(path, order, date):
            c = Campaign()
            for replica in order:
                add(c, replica=replica, cpu=10+replica)
                add(c, "c1", replica=replica, cpu=4+replica, local=True)
                add(c, "c2", replica=replica, cpu=3+replica, status="no_progress")
            add(c, "r4", source="physical", family="measured", session="s1", split="test",
                status="guard_stop")
            manifest = c.write(path, **META, generated_utc=date)
            self.assertEqual(validate(path), manifest)
            manifest.pop("generated_utc")
            return manifest, export(path, path / "views")

        a, b = self.root / "a", self.root / "b"
        self.assertEqual(generate(a, [0, 1], STAMP), generate(b, [1, 0], "2026-02-01T00:00:00Z"))
        static, local = (rows(a / f"views/{name}.jsonl") for name in ("static", "local"))
        self.assertEqual(len(static), 7)
        self.assertEqual(len(local), 2)
        for row in local:
            self.assertEqual(row["features"], {"holes": 3})
            self.assertEqual(row["label"]["cpu_ns"], 2)
        for row in static:
            status = row["run"]["status"]
            if status != "success":
                self.assertEqual(row["excluded"], status)
                self.assertIsNone(row["pareto"])
            else:
                win = row["config"]["driver_stage"] == "c1"
                self.assertEqual(row["pareto"], win)
                self.assertEqual(row["verdict"], "preferred" if win else "dominated")
        with (a / "comparisons.tsv").open() as stream:
            comparisons = list(csv.DictReader(stream, delimiter="\t"))
        cpu = [r for r in comparisons if r["metric"] == "cpu_ns" and r["valid"] == "1"]
        self.assertEqual([(r["delta"], r["variability"]) for r in cpu], [("-6", "2")]*2)

    def test_uncertain(self):
        for gain, verdict in ((0, "tie"), (1, "abstain")):
            c = Campaign()
            for i in range(2):
                add(c, "r4", i, cpu=10+2*i)
                add(c, "c2", i, cpu=10+2*i-gain)
            c.write(self.root, **META)
            export(self.root, self.root)
            self.assertEqual({r["verdict"] for r in rows(self.root/"static.jsonl")}, {verdict})

    def test_leakage_and_frozen_plan(self):
        for key in ("family_id", "trace_hash", "session_id", "source_run_ids"):
            with self.subTest(key=key):
                c = Campaign()
                parent = add(c, session="original")
                derivation = (dict(source_run_ids=[parent], formula_version="derived-v1")
                              if key == "source_run_ids" else {})
                add(c, "c1", family="burst" if key == "family_id" else "new", split="test",
                    session="original" if key == "session_id" else "new", **derivation)
                if key == "trace_hash":
                    c.data["scenarios"][1][key] = c.data["scenarios"][0][key]
                with self.assertRaisesRegex(ValueError, "split leakage"):
                    c.freeze()
        c = Campaign()
        add(c)
        c.freeze()
        with self.assertRaises(ValueError):
            add(c, "c2")
        c.data["runs"][0]["split"] = "test"
        with self.assertRaises(ValueError):
            c.write(self.root, **META)

    def test_bad_rows(self):
        changes = [
            lambda d: d["windows"].append(dict(d["windows"][0], window_id="overlap")),
            lambda d: d["windows"].append(d["windows"][0]),
            lambda d: d["windows"][0]["raw_deltas"].update(unhandled=42),
            lambda d: d["windows"][0]["raw_deltas"].update(x=-1),
            lambda d: d["windows"][0]["denominators"].update(useful_bytes=0),
            lambda d: d["windows"][0]["denominators"].update(client_ns=99),
            lambda d: d["windows"][0]["metrics"].update(cpu_ms_MiB=42),
            lambda d: d["windows"][0]["metrics"].update(latency_ns=None),
            lambda d: d["windows"][0]["metrics"].update(cpu_ns=101),
            lambda d: d["windows"][0]["sample_counts"].clear(),
            lambda d: d["windows"][0].update(run_id="1"*64),
            lambda d: d["windows"][0].update(counter_evidence={"tx_descriptors": {"before": 2, "after": 1}}),
            lambda d: d["decisions"][0]["observable_state"].update(future=42),
            lambda d: d["decisions"][0].update(outcome_window_id="not-there"),
            lambda d: d["decisions"][0].update(selected_action="ACK"),
            lambda d: d["outcomes"].pop(),
            lambda d: d["runs"][0]["assumptions"].update(password="test"),
            lambda d: d["windows"][0]["flags"].append("192.0.2.1"),
        ]
        for change in changes:
            with self.subTest(line=change.__code__.co_firstlineno):
                c = Campaign()
                add(c, local=True)
                change(c.data)
                with self.assertRaises(ValueError):
                    c.write(self.root, **META)
        c = Campaign()
        add(c, source="physical", session="s", local=True)
        with self.assertRaisesRegex(ValueError, "simulation"):
            c.write(self.root, **META)

    def test_tampering(self):
        c = Campaign()
        add(c)
        m = c.write(self.root, **META)
        path = self.root / "manifest.json"
        m["units"]["clock"] = "ms"
        path.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError, "units"):
            validate(self.root)
        path.write_text('{"units":1,"units":2}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate(self.root)
        c.write(self.root, **META)
        (self.root / "outcomes.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "hashes"):
            validate(self.root)

    def test_cpu_and_units(self):
        c = Campaign()
        add(c)
        w = c.data["windows"][0]
        w["raw_deltas"].update(cpu_irq_ns=1, cpu_napi_ns=2, cpu_deferred_ns=4, cpu_task_ns=3,
                               cpu_idle_ns=90)
        c.write(self.root, **META)
        w["raw_deltas"]["cpu_idle_ns"] = 91
        with self.assertRaisesRegex(ValueError, "CPU time"):
            c.write(self.root, **META)
        w["raw_deltas"].update(cpu_idle_ns=90, cpu_napi_ns=3)
        with self.assertRaisesRegex(ValueError, "CPU accounting"):
            c.write(self.root, **META)
        w["raw_deltas"]["cpu_napi_ns"] = 2
        w["metrics"]["latency_ms"] = 1
        with self.assertRaisesRegex(ValueError, "unit"):
            c.write(self.root, **META)

    def test_censored_at_stop(self):
        c = Campaign()
        add(c, local=True, status="no_progress")
        c.data["decisions"][0]["time_ns"] = 100
        with self.assertRaisesRegex(ValueError, "after observation"):
            c.write(self.root, **META)
        c.data["outcomes"][1].update(censored=True, cpu_ns=None)
        c.write(self.root, **META)
        export(self.root, self.root)
        self.assertIsNone(rows(self.root / "local.jsonl")[0]["label"]["cpu_ns"])

    def test_wrap(self):
        self.assertEqual(counter_delta(250, 1, width=8, wraps=1, proof="counted"), 7)
        for opts in ({}, {"width": 8}, {"wraps": 1}, {"width": 8, "wraps": 1}):
            with self.assertRaises(ValueError):
                counter_delta(250, 1, **opts)


if __name__ == "__main__":
    unittest.main()
