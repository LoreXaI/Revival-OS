"""Contratto e separazione delle fasi con una fixture sintetica."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import canonical, digest
from . import rc8


def example():
    data = ["record fase direzione cesa_rtorrent cesa_smb byte_smb pezzi "
            "smb_MiB_s recheck_MiB_s sovrapposizione_s fit_allowed"]
    for name, phase, direction, mode in rc8.cases():
        rate = 4 if direction == "get" else 2
        if mode != "on/on":
            rate = 99
        if phase == "sustain":
            rate += 1
        data.append(f"{name} {phase} {direction} {mode.replace('/', ' ')} "
                    f"25165824 385 {rate} 30 1 False")
    return "\n".join(data).replace(" ", "\t").encode()


class Retrospective(unittest.TestCase):
    def test_only_matched_reference(self):
        rows = rc8.diagnostic(example())
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["n"] == 33 for r in rows))
        get = next(r for r in rows if r["metric"] == "smb_MiB_s" and r["direction"] == "get")
        self.assertEqual(get["pooled"]["reference"], 3)
        self.assertEqual(get["directional"], dict(reference=4, mae=1, bias=-1, max_abs=1))

    def test_reject_incomplete_or_incompatible(self):
        raw = example()
        for bad in (raw.rsplit(b"\n", 1)[0], raw + b"\n" + raw.splitlines()[-1],
                    raw.replace(b"put-66", b"put-64"), raw.replace(b"385", b"384"),
                    raw.replace(b"False", b"True"), raw.replace(b"\t30\t", b"\tnan\t")):
            with self.assertRaises(ValueError):
                rc8.diagnostic(bad)

    def test_catalog_only_and_digest(self):
        sample = example()
        pin = digest(sample)
        with tempfile.TemporaryDirectory() as tmp, patch.object(rc8, "PIN", pin):
            folder = Path(tmp)
            data = folder / rc8.FILE
            data.write_bytes(sample)
            meta = dict(topic="archivio-hw1", version="v1", fit_allowed=False, attachments={rc8.FILE: pin})
            (folder / "manifest.json").write_bytes(canonical(meta))
            report = rc8.review(folder)
            self.assertEqual(report["event"]["op"], "index")
            self.assertEqual(report["receipt"], dict(archived=digest(canonical(meta)),
                                                    comparable=False, fit_allowed=False))
            (folder / "manifest.json").write_bytes(canonical(dict(meta, fit_allowed=True)))
            with self.assertRaisesRegex(ValueError, "manifest policy"):
                rc8.review(folder)
            (folder / "manifest.json").write_bytes(canonical(meta))
            data.write_bytes(sample + b"\n")
            with self.assertRaisesRegex(ValueError, "digest"):
                rc8.review(folder)
