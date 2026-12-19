import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from hashlib import sha256
from adapters.k5_exchange import ROOT,load,ratios,encode

class Exchange(unittest.TestCase):
    def setUp(self):
        self.m,self.d=load(ROOT/"fixture")
        self.w=self.d["windows"][0]
        self.f=self.d["tcp"][0]

    def read(self,tamper=False):
        with TemporaryDirectory() as tmp:
            for name,rows in self.d.items():
                raw="".join(encode(r)+"\n" for r in rows).encode()
                (Path(tmp)/(name+".jsonl")).write_bytes(raw)
                self.m["file_hashes"][name+".jsonl"]=sha256(raw).hexdigest()
            (Path(tmp)/"manifest.json").write_text(encode(self.m))
            if tamper:
                (Path(tmp)/"tcp.jsonl").write_text("")
            load(tmp)

    def test_digest_and_clocks(self):
        self.assertAlmostEqual(ratios(self.w,self.m),102.4)
        self.m["clock"]["app"]="different"
        self.assertIsNone(ratios(self.w,self.m))
        with self.assertRaisesRegex(ValueError,"digest"):
            self.read(True)

    def test_timeout_and_replacement(self):
        self.w.update(status="timeout",stop_reason="deadline")
        self.f.update(continuous=False)
        with self.assertRaisesRegex(ValueError,"replaced"):
            self.read()
        self.f.update(bytes_delta=None,retrans_delta=None,
                      missing_reason={"bytes_delta":"replaced","retrans_delta":"replaced"})
        self.read()
        self.f["missing_reason"].clear()
        with self.assertRaisesRegex(ValueError,"missing reason"):
            self.read()

    def test_keys_and_poll(self):
        self.d["tcp"].append(self.f.copy())
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.read()
        self.d["tcp"].pop()
        self.d["poll"][0]["exit_ns"]=2000
        with self.assertRaisesRegex(ValueError,"poll order"):
            self.read()

    def test_hosts(self):
        self.m["controllers"][1]["sata_count"]=0
        with self.assertRaisesRegex(ValueError,"inactive"):
            self.read()

    def test_order(self):
        self.w.update(dashboard_count=2,dashboard_p95_ns=9,dashboard_p99_ns=5)
        with self.assertRaisesRegex(ValueError,"dashboard order"):
            self.read()
        self.w.update(dashboard_p95_ns=3)
        self.d["poll"][0].update(ext_ns=[5000])
        with self.assertRaisesRegex(ValueError,"EXT before MAIN"):
            self.read()
