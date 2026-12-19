import tempfile
import unittest
from pathlib import Path

from adapters.sim05 import record
from dataset import Campaign, audit
from dataset.k5 import check_polls, contrast, validate, write
from dataset.rules import digest
from profiles.sim05 import cases, phase_case
from profiles.workloads import STAGES, arrivals, SEEDS
from sim05 import migrate


class CampaignTests(unittest.TestCase):
    def test_pairing(self):
        seen={}
        for case in cases():
            key=digest(case.events)
            self.assertEqual(seen.setdefault(key,case.split),case.split)
        for seed in SEEDS:
            for name,phase in (("spaced",80000),("edge",320000)):
                case=phase_case(phase,seed,"high")
                self.assertEqual(case.events,tuple(arrivals(name,"light",seed)))

    def test_shifted(self):
        c=Campaign()
        rows=[]
        for engine in ("atomic","timed"):
            for seed in SEEDS:
                case=phase_case(320000,seed,"high",engine=engine)
                for stage,_ in STAGES:
                    row,_=record(c,case,stage)
                    rows.append(row)
        metrics=[r for r in contrast(rows) if r["metric"]=="cpu_ns"]
        self.assertEqual(len(metrics),2)
        self.assertGreater(metrics[0]["c2_minus_c1_min"],0)
        self.assertLess(metrics[1]["c2_minus_c1_max"],0)

    def test_extension(self):
        c=migrate()
        rows,polls=[],[]
        for case in cases(True):
            for stage,_ in STAGES:
                row,events=record(c,case,stage)
                rows.append(row)
                polls.extend(events)
        audit(c.data)
        self.assertEqual(len(c.data["runs"]),len(rows)+99)
        self.assertEqual(len(set(x["pair_id"] for x in c.data["runs"][99:])),len(rows)//3)
        check_polls(c.data,polls)
        with self.assertRaisesRegex(ValueError,"timing links"):
            check_polls(c.data,polls[:-1])
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"sample"
            info=write(folder,c,rows,polls,git_sha="1"*40,dirty=True,
                       source_refs=[dict(test="sample")],license="GPL-3.0-or-later")
            self.assertEqual(validate(folder),info)
            (folder/"poll.jsonl").write_text("")
            with self.assertRaisesRegex(ValueError,"extension digest"):
                validate(folder)

    def test_incomplete(self):
        c=Campaign()
        case=next(x for x in cases() if x.workload=="censored")
        rows=[]
        for stage,_ in STAGES:
            row,phases=record(c,case,stage)
            rows.append(row)
            self.assertEqual(row["status"],"timeout")
            self.assertTrue(row["pending_rx"])
            self.assertTrue(phases)
        self.assertTrue(all(x["c1_c2"]=="abstain" for x in contrast(rows)))
