from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

from adapters.physical import add_physical
from adapters.simulation import simulate
from dataset import Campaign, export, validate
from profiles.workloads import arrivals, seed_for, FAMILIES, SEEDS, MASKS
from runner import inputs, summary


class Replay(unittest.TestCase):
    def test_isolation(self):
        seen = {}
        for (net,disk), split in FAMILIES.items():
            for seed in SEEDS:
                for mode in MASKS:
                    trace = tuple(arrivals(net, disk, seed_for(split,seed), mode))
                    self.assertEqual(seen.setdefault(trace,split),split)

    def test_sample(self):
        campaign = Campaign()
        add_physical(campaign)
        traces = simulate(campaign,small=True)
        for rid,(_,_,events) in traces.items():
            seen = {0}
            for event in events:
                self.assertIn(event["parent"], seen)
                self.assertNotIn(event["event_id"], seen)
                seen.add(event["event_id"])
        self.assertEqual(len(traces),6)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            info = campaign.write(folder,git_sha="1"*40,dirty=True,
                                  source_refs=inputs(),license="GPL-3.0-or-later",
                                  supplements={"matrix.tsv":summary(campaign.data,traces),
                                               "timeline.jsonl":b""})
            self.assertEqual(info,validate(folder))
            export(folder,folder/"views")
            def read(name):
                return [json.loads(line) for line in (folder/"views"/name).read_text().splitlines()]
            rows = read("static.jsonl")
            self.assertEqual(Counter(row["run"]["status"] for row in rows),
                             dict(success=89, guard_stop=3, timeout=1, no_progress=1, error=1))
            simulated = {r["run"]["run_id"] for r in rows if r["run"]["source_kind"]=="simulated"}
            self.assertTrue(all(x["provenance"]["run_id"] in simulated for x in read("local.jsonl")))
            for r in rows:
                if r["run"]["status"] != "success":
                    self.assertEqual(r["verdict"],"exclude")
            (folder/"timeline.jsonl").write_bytes(b"tamper")
            with self.assertRaisesRegex(ValueError, "file hashes"):
                validate(folder)
