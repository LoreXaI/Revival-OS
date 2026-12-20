# SPDX-License-Identifier: GPL-3.0-or-later
"""Only public reduced values are required. No replay against any device."""
import unittest
import native_probe as p
from native_probe import x


class TestStandalone(unittest.TestCase):
    def test_batch(self):
        folder = p.HERE / "sim06" / p.BATCH
        manifest = x.read(folder / "manifest.json")
        self.assertFalse(manifest["timing_eligible"] or manifest["fit_allowed"])
        self.assertEqual(p.digest(p.HERE / "native_probe.py"), manifest["source_sha256"]["reducer"])
        for name in ("windows.jsonl","tcp.jsonl"):
            self.assertEqual(p.digest(folder / name), manifest["file_hashes"][name])
        raw_rows = (folder / "windows.jsonl").read_bytes().splitlines()
        self.assertEqual(len(raw_rows), manifest["records"])
        self.assertEqual(manifest["plan_count"], manifest["records"] + manifest["unstarted"])
        for i, raw in enumerate(raw_rows, 1):
            row = x.decode(raw)
            self.assertEqual(row["order"], i)
            self.assertIsNone(row["smb_bytes"])
            self.assertIsNone(row["worker_cpu_ns"])
            self.assertEqual({k for k,v in row.items() if v is None}, set(row["missing_reason"]))
            if row["status"] == "interrupted":
                self.assertIsNone(row["provider"])
                continue
            stage, kib = row["stage"], row["batch_bytes"] // 1024
            r = dict(row["probe_measurement"], stage=stage, batch_B=kib*1024,
                     message_B=p.LENGTHS[stage], requested="marvell", reason="verified",
                     ok=True, bound_cbc=row["provider_drivers"][0],
                     bound_ecb=row["provider_drivers"][1])
            replay = p.observation(i,kib,stage,x.encode(r),True)
            for k in replay:
                if k != "source_row_sha256":
                    self.assertEqual(row[k], replay[k])
            if stage == "full":
                for field,value in (("bound_cbc","cbc-aes-aesni"),("tag_ok",0),("send",1)):
                    with self.assertRaises(ValueError):
                        p.observation(i,kib,stage,x.encode(dict(r, **{field:value})),True)

    def test_interrupted(self):
        row = p.observation(1,32,"kat",b"partial",False)
        self.assertEqual(row["status"],"interrupted")
        for field in ("provider","cesa_ops","start_ns","integrity","smb_bytes"):
            self.assertIsNone(row[field])
            self.assertIn(field,row["missing_reason"])


if __name__ == "__main__":
    unittest.main()
