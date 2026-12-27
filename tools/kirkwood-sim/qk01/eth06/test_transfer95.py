import json
import unittest

from . import transfer95 as t, supplement95 as s


def proof(boot, kernel='c', root='d'):
    return t.pack(dict(rc=0, stderr='', result='verified', script_sha256='e'*64, stdout=(
        f"identity boot_sha256={boot*64} p1_sha256={root*64}\n"
        f"BOOT91_R4_VERIFIED boot_sha256={boot*64} kernel_notes={kernel*64} test\n")))


class Transfer(unittest.TestCase):
    def setUp(self):
        old = proof('a')
        self.rows = [dict(spec=p, timing=dict(ns=p['position']), delta_only={}) for p in s.plan()]
        self.data = t.pack(dict(boot_proof_sha256=t.digest(old), schema='eth06-prospective-95-v1',
                                observations=0, fit_allowed=False, rows=self.rows))
        self.args = self.data, t.digest(self.data), old
        self.veto = 'f'*64

    def test_new_boot_only(self):
        for other in (proof('a'), proof('b', kernel='e'), proof('b', root='e')):
            with self.assertRaises(ValueError):
                t.transfer(*self.args, other, self.veto)

    def test_unchanged_rows_and_separate_score(self):
        new = proof('b')
        raw = t.transfer(*self.args, new, self.veto)
        self.assertEqual(self.rows, json.loads(raw)['rows'])
        r = t.compare(*self.args, new, self.veto, t.digest(raw), [None]*12)
        self.assertEqual(r['scope'], 'transfer')
        self.assertIsNone(r['contrasts']['rx'])
        with self.assertRaises(ValueError):
            t.compare(*self.args, new, self.veto, t.digest(self.data), [None]*12)
        with self.assertRaises(ValueError):
            t.compare(*self.args, new, self.veto, t.digest(raw),
                      [dict(manifest_sha256='1'*64, boot_sha256='a'*64)]+[None]*11)
