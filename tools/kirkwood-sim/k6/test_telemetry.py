from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from .common import decode
from .fixtures import cases,generate
from .telemetry import reduce,verify


class Telemetry(unittest.TestCase):
    def test_examples(self):
        with TemporaryDirectory() as tmp:
            generate(Path(tmp))
            for family in ("cesa","eth-t0"):
                path=Path(tmp)/family
                meta=decode((path/"manifest.json").read_bytes())
                raw=(path/"records.jsonl").read_bytes()
                stats,rows=verify(meta,raw)
                self.assertEqual(stats["rejected"],1)
                self.assertEqual(meta["kind"],"simulated")
                self.assertEqual((stats["accepted"],stats["duplicates"]),(4,1) if family=="cesa" else (3,0))
                with self.assertRaisesRegex(ValueError,"digest"):
                    verify(meta,raw+b" ")

    def test_labels(self):
        stats,rows=reduce(cases("cesa"),"cesa")
        self.assertEqual([r["derived"]["provider"] for r in rows],
                         ["forced_software_verified","unknown","mixed","confirmed_cesa"])
        self.assertIsNone(rows[1]["derived"]["system_ms_MiB"])
        self.assertIsNone(rows[3]["derived"]["system_ms_MiB"])
        self.assertEqual(stats["missing"]["tcp_bytes"],1)

    def test_no_invented_signal(self):
        stats,rows=reduce(cases("eth-t0"),"eth-t0")
        self.assertEqual([r["derived"]["software_gap_ns"] for r in rows],[10,None,None])
        self.assertTrue(all(r["raw"]["line_ns"] is None for r in rows))
        self.assertEqual(stats["errors"]["poll order"],1)

    def test_conflict(self):
        r=next(cases("cesa"))
        stats,_=reduce([r,dict(r,smb_bytes=31)],"cesa")
        self.assertEqual(stats["rejected"],1)
