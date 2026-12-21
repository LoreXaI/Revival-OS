# SPDX-License-Identifier: GPL-2.0-or-later
"""Synthetic coverage tests. No network, filesystem fixtures or live samples."""
import copy
import itertools
import json
import unittest

if __package__:
    from .session import measure
else:
    from session import measure


MS = 1_000_000


def example():
    bounds = [
        dict(worker="same-pseudonym", user_ticks=u, system_ticks=s,
             start_ns=a * MS, end_ns=b * MS)
        for a, b, u, s in [(0, 40, 100, 50), (4450, 4550, 221, 130),
                           (7800, 7900, 320, 220), (13100, 13200, 450, 297)]
    ]
    spans = [dict(start_ns=a * MS, end_ns=b * MS)
             for a, b in [(100, 4100), (4600, 7600), (8000, 13000)]]
    return bounds, spans


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.b, self.s = example()

    def invalid(self, dose=3):
        with self.assertRaises(ValueError):
            measure(dose, self.b, self.s)

    def test_exact_and_reused_boundary(self):
        saved = copy.deepcopy((self.b, self.s))
        r = measure(3, self.b, self.s)
        self.assertEqual(saved, (self.b, self.s))
        payload = json.dumps(r, sort_keys=True, allow_nan=False)
        self.assertNotIn("same-pseudonym", payload)
        self.assertEqual(r, json.loads(payload))
        self.assertIsNone(r["worker_active_only_ms"])
        a = r["cumulative"]
        self.assertEqual((a["count"], a["payload_mib"]), (3, 147))
        self.assertEqual([x["worker_ticks"] for x in r["per_get"]], [201, 189, 207])
        self.assertEqual((a["user_ticks"], a["system_ticks"], a["worker_ms"]),
                         (350, 247, 5970))
        self.assertEqual(a["worker_ms_per_get"], 1990)
        self.assertEqual(a["worker_ms_per_mib"], 5970 / 147)
        self.assertEqual(a["truncation_only_abs_lt_ms_per_get"], 20 / 3)
        self.assertEqual(a["pre_ns"], [60 * MS, 100 * MS])
        self.assertEqual(a["post_ns"], [100 * MS, 200 * MS])
        self.assertEqual(a["counter_span_ns"], [13060 * MS, 13200 * MS])
        self.assertEqual(r["get_elapsed_ns"], [4000 * MS, 3000 * MS, 5000 * MS])
        self.assertEqual(r["inter_get_ns"], [500 * MS, 400 * MS])
        self.assertEqual(a["elapsed_ns"], 12900 * MS)
        self.assertEqual(a["active_ns"], 12000 * MS)
        self.assertEqual(a["gap_ns"], 900 * MS)
        self.assertEqual(a["elapsed_ns_per_get"], 4300 * MS)
        self.assertAlmostEqual(a["throughput_mib_s"], 147 / 12.9)
        self.assertAlmostEqual(a["active_throughput_mib_s"], 147 / 12)
        self.assertEqual(r["first"], r["per_get"][0])
        self.assertEqual(r["first"]["post_ns"], [350 * MS, 450 * MS])
        self.assertEqual(r["steady"]["pre_ns"], [50 * MS, 150 * MS])
        self.assertEqual(r["steady"]["worker_ms_per_get"], 1980)
        self.assertEqual(r["steady"]["gap_ns"], 400 * MS)
        self.assertEqual(a["elapsed_ns"], r["first"]["elapsed_ns"]
                         + r["inter_get_ns"][0] + r["steady"]["elapsed_ns"])
        for k in ("user_ticks", "system_ticks", "worker_ticks", "worker_ms"):
            self.assertEqual(a[k], sum(x[k] for x in r["per_get"]))
            self.assertEqual(a[k], r["first"][k] + r["steady"][k])

    def test_partial_does_not_invent_per_get(self):
        ref = measure(3, self.b, self.s)
        for one, two in itertools.product((False, True), repeat=2):
            b = [self.b[0], self.b[1] if one else None,
                 self.b[2] if two else None, self.b[-1]]
            r = measure(3, b, self.s)
            self.assertEqual(r["missing_boundaries"], [i for i,v in enumerate(b) if v is None])
            for k in ("first", "steady"):
                self.assertEqual(r[k], ref[k] if one else None)
            for k in ("cumulative", "get_elapsed_ns", "inter_get_ns"):
                self.assertEqual(r[k], ref[k])
            for i, seen in enumerate((one, one and two, two)):
                self.assertEqual(r["per_get"][i], ref["per_get"][i] if seen else None)

    def test_one_get_zero_delta(self):
        self.b[1].update(user_ticks=100, system_ticks=50)
        r = measure(1, self.b[:2], self.s[:1])
        self.assertIsNone(r["steady"])
        self.assertEqual(r["first"], r["cumulative"])
        self.assertEqual(r["first"]["worker_ticks"], 0)
        self.assertEqual(r["inter_get_ns"], [])
        self.assertEqual(r["first"]["throughput_mib_s"], 49 / 4)

    def test_large_monotonic_origin(self):
        a = measure(3, self.b, self.s)
        for obj in self.b + self.s:
            for k in ("start_ns", "end_ns"):
                obj[k] += 2**59 + 13
        self.assertEqual(a, measure(3, self.b, self.s))

    def test_shape(self):
        for d in (False, 0, -1, 3.0, "3", 2, 4):
            self.invalid(d)
        for where in (self.b, self.s):
            for i, item in enumerate(where):
                for key in item:
                    altered = item.copy()
                    del altered[key]
                    where[i] = altered
                    self.invalid()
                where[i] = item
        for where,i in ((self.b,0), (self.b,3), (self.s,1)):
            item = where[i]
            where[i] = None
            self.invalid()
            where[i] = item

    def test_fields(self):
        for token in ("", " ", "different", None, True, 123):
            self.b[1]["worker"] = token
            self.invalid()
        self.b, self.s = example()
        for row in (self.b[0], self.s[0]):
            for k in set(row)-{"worker"}:
                prior = row[k]
                for bad in (False, True, -1, None, "1", 1.0):
                    row[k] = bad
                    self.invalid()
                row[k] = prior

    def test_reset_across_missing_interior(self):
        self.b[1] = None
        for k in ("user_ticks", "system_ticks"):
            prior = self.b[2][k]
            self.b[2][k] = self.b[0][k] - 1
            self.invalid()
            self.b[2][k] = prior

    def test_order_and_empty(self):
        for row in self.s + self.b:
            prior = row["end_ns"]
            for change in (0,-1):
                row["end_ns"] = row["start_ns"] + change
                self.invalid()
            row["end_ns"] = prior
        for i in range(3):
            for row,field,border in ((self.b[i],"end_ns",self.s[i]["start_ns"]),
                                     (self.b[i+1],"start_ns",self.s[i]["end_ns"])):
                prior = row[field]
                row[field] = border
                self.invalid()
                row[field] = prior
        self.b[1] = None
        for n in (4100, 4099):
            self.s[1]["start_ns"] = n * MS
            self.invalid()


if __name__ == "__main__":
    unittest.main()
