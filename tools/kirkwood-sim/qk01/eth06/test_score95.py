import copy
from hashlib import sha256
import json
import unittest

from . import score95 as c, supplement95 as s


class Blind(unittest.TestCase):
    def setUp(self):
        boot = 'a'*64
        proof = json.dumps(dict(result='verified', rc=0,
                                stdout=f'identity boot_sha256={boot} p1=ok')).encode()
        slots = [dict(spec=r, timing=dict(rx_ns=r['position']), delta_only=dict(busy_ms=20))
                 for r in s.plan()]
        self.rows = [dict(spec=p, campaign='eth06-95', boot_sha256=boot,
                          manifest_sha256=f"{p['position']:064x}", fit_allowed=False,
                          admitted=True, coverage=True, integrity=True,
                          postflight=True, released=True, probes_off=True,
                          outer_before=s.BASE, outer_after=s.BASE, metrics=dict(rx_ns=2, busy_ms=50),
                          inner_before=p['selectors'], inner_after=p['selectors'])
                     for p in s.plan()]
        raw = json.dumps(dict(schema='eth06-prospective-95-v1', observations=0, fit_allowed=False,
                              boot_proof_sha256=sha256(proof).hexdigest(), rows=slots)).encode()
        self.params = raw, sha256(raw).hexdigest(), proof

    def test_signed(self):
        d = c.score(*self.params, self.rows)
        self.assertEqual(d['cells'][2]['rx_ns']['signed'], -1)
        self.assertNotIn('busy_ms', d['cells'][2])
        self.assertEqual(d['contrasts']['rx']['rx_ns']['joint']['absolute_if_zero'], 0)
        self.assertEqual(d['contrasts']['mixed']['rx_ns']['joint']['predicted'], -3)

    def test_missing(self):
        self.rows[5] = None
        d = c.score(*self.params, self.rows)
        self.assertIsNone(d['cells'][5])
        self.assertIsNone(d['contrasts']['smb'])
        self.assertIsNotNone(d['contrasts']['mixed'])
        self.assertIsNotNone(d['cells'][6])

    def test_exclusion(self):
        for k, v in [('boot_sha256', '3'*64), ('manifest_sha256', self.rows[9]['manifest_sha256']),
                     ('probes_off', False), ('released', False), ('fit_allowed', True),
                     ('spec', s.plan()[4]), ('admitted', False), ('inner_before', s.BOTH)]:
            rows = copy.deepcopy(self.rows)
            rows[0][k] = v
            with self.assertRaises(ValueError):
                c.score(*self.params, rows)
        with self.assertRaises(ValueError):
            c.score(self.params[0]+b' ', *self.params[1:], self.rows)

    def test_scope(self):
        rx = dict(duration_ns=10, MiB_s=1, progress_ns=[1],
                  system=dict(busy_ms=30, softirq_ms=10))
        smb = dict(duration_ns=9, MiB_s=2, gaps_ns=[4, 3, 2], ge500ms=0,
                   system=dict(busy_ms=20, softirq_ms=0))
        web = dict(https_duration_ns=1, https_MiB_s=1, https_first_ns=1, https_max_gap_ns=1,
                   margins_pc_ns=[1, 2, 3, 4])
        d = c.project('mixed', rx=rx, smb=smb, concurrent=web)
        self.assertEqual((d['busy_ms'], d['softirq_ms'], d['smb_gap_ns']), (30, 10, 3))
        with self.assertRaises(ValueError):
            c.project('mixed', rx=rx, smb=smb)
