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

    def test_quality(self):
        for field,value in (("coverage_ns",1000001),("read_max_bytes",0),("integrity",False)):
            before=self.w[field]
            self.w[field]=value
            with self.assertRaises(ValueError):
                self.read()
            self.w[field]=before
        self.d["windows"].append(dict(self.w,window_id="second"))
        with self.assertRaisesRegex(ValueError,"overlapping"):
            self.read()

    def test_explicit_projection(self):
        from adapters.import_k5 import project
        from dataset import Campaign, audit
        c=Campaign()
        with self.assertRaisesRegex(ValueError,"physical projection only"):
            project(c,self.m,self.w,"test")
        self.m["source_kind"]="physical"
        self.m["clock"]["app"]="different"
        project(c,self.m,self.w,"test")
        audit(c.data)
        self.assertFalse(c.data["decisions"])
        self.assertNotIn("cpu_ms_MiB",c.data["windows"][0]["metrics"])
        self.assertEqual(c.data["windows"][0]["raw_deltas"]["counter_cpu_ns"],400000)
        self.assertEqual(c.data["outcomes"][0]["useful_bytes"],4096)
        self.w.update(coverage_ns=500000,window_id="w1")
        project(c,self.m,self.w,"test")
        audit(c.data)
        self.assertEqual(c.data["runs"][1]["coverage_ns"],500000)
        self.assertIsNone(c.data["windows"][1]["end_ns"])

    def test_from_git_in_subdirectory(self):
        from adapters.import_k5 import from_git, BASE
        import shutil
        import subprocess
        with TemporaryDirectory() as work:
            folder=Path(work)
            def git(*args):
                return subprocess.check_output(["git","-C",work,*args],text=True).strip()
            git("init","-q")
            shutil.copytree(ROOT/"fixture",folder/BASE/"example")
            git("add",BASE)
            git("-c","user.name=Offline","-c","user.email=test@example.invalid",
                "-c","commit.gpgsign=false","commit","-qm","fixture")
            repo=folder/"tools"/"kirkwood-sim"
            repo.mkdir(parents=True)
            result=from_git(git("rev-parse","HEAD"),"example",repo)
            self.assertEqual(result["counts"],dict(windows=1,tcp=1,poll=1))
            self.assertEqual(result["projected"],[])
