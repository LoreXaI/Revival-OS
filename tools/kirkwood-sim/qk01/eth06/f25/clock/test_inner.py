# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

if __package__:
    from .inner_example import case, seal, inner
else:
    from inner_example import case, seal, inner


class InnerTest(unittest.TestCase):
    def test_saturated(self):
        d = case()
        report = inner.decode.decode(d["raw"],d["meta"])
        got = inner.interior(**d)
        self.assertFalse(inner.decode.export(report,receiver=False,error_ns=1)["local_complete"])
        self.assertFalse(got["full_capture_complete"])
        self.assertFalse(got["fit_allowed"])
        self.assertEqual(got["lost_before"],307)
        self.assertEqual(got["support_ns"],[4910,5580])
        self.assertEqual(got["guaranteed_pretrigger_ns"],[501,5999])
        self.assertEqual([p["wire_id"] for p in got["pairs"]],[11,12])
        self.assertEqual([p["delay_ns"] for p in got["pairs"]],[[8,32],[8,32]])

    def test_adjacent_local(self):
        self.assertIsNone(inner.interior(**case(competitor=True)))

    def test_adjacent_wire(self):
        d = case()
        d["policy"]["ack_path_ns"] = [0,400]
        self.assertIsNotNone(inner.interior(**seal(d)))
        # E4870 -> L[4959,4981], outside the core and compatible with ACK L5300.
        d["wire"].insert(0,dict(d["wire"][1], ns=4870, id=10))
        self.assertIsNone(inner.interior(**seal(d)))

    def test_clock_membership(self):
        for focus in ([4999,5500],[4990,5301],[4990,5280],[4990,5919],[581,5500],
                      [4990,5291],[4990,5289],[5002,5500]):
            with self.subTest(focus=focus):
                d = case()
                d["policy"]["focus_ns"] = focus
                self.assertIsNone(inner.interior(**seal(d)))

    def test_unavailable_evidence(self):
        for k in inner.REQUIRED:
            d = case()
            d["proof"][k] = False
            self.assertIsNone(inner.interior(**d))
        for k,v in (("anchor_sha256","0"*64),("origins",[71,92]),("scope_sha256",None)):
            d = case()
            d["proof"][k] = v
            self.assertIsNone(inner.interior(**d))
        for k,v in (("wire_span_ns",[4800,9000]),("wire_span_ns",[200,5470]),
                    ("wire_span_ns",[0,9000]),("local_error_ns",11),
                    ("wire_error_ns",None),("drift_ppm",None),("ack_path_ns",[0,None])):
            d = case()
            d["policy"][k] = v
            self.assertIsNone(inner.interior(**seal(d)),k)

    def test_missing_peer(self):
        d = case()
        d["wire"].pop()
        self.assertIsNone(inner.interior(**seal(d)))

    def test_geometry(self):
        for n in (0,2):
            self.assertIsNone(inner.interior(**case(segments=n)))
        for k,v in (("ack",None),("seq",71+2**31),("id",12),("error_ns",2)):
            d = case()
            d["wire"][0][k] = v
            self.assertIsNone(inner.interior(**seal(d)))

    def test_invalid_ring(self):
        for k,v in (("unanchored",1),("errors",1),("tail_remaining",60),
                    ("trigger",False),("circular",False)):
            d = case()
            d["meta"][k] = v
            self.assertIsNone(inner.interior(**seal(d)))
        d = case()
        d["raw"] = d["raw"][:-1]
        self.assertIsNone(inner.interior(**seal(d)))
