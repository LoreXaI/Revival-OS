# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic only. No driver, host clock or network."""
import unittest
if __package__:
    from . import decode_v2 as v2, inner_example, inner, example
else:
    import decode_v2 as v2
    import inner_example, inner, example


def line(cap=524288, port=0, suffix="0 0 0 0"):
    return f"f25-v2 {port} {cap} 7 7 0 0 0 {suffix}\n"


def meta(n=7, **kw):
    return example.meta(n, stop_on_retransmit=False) | kw


RAW = b"".join(example.LOCAL)


class Decoder(unittest.TestCase):
    def test_ctrl(self):
        for cap in (4096,16384,32768,65536,131072,262144,524288):
            d = v2.header(line(cap).encode())
            self.assertEqual(d, meta(capacity=cap))
            self.assertEqual(v2.headers(line(cap)),[d])
        both = line(262144) + line(262144,1)
        self.assertEqual(v2.ROW.size*sum(r["capacity"] for r in v2.headers(both)),16<<20)
        for s in (line()+line(4096,1),line(4096,1),both+line(4096,1),
                  line(4096)*2, line(8192),line(524288,1),line().rstrip(),
                  line(4096)+line(4096,1,"1 0 0 0"),line(4096)+line(4096,1,"0 0 0 1")):
            with self.assertRaises(ValueError):
                v2.headers(s)

    def test_boolean_and_manual_contract(self):
        for suffix in ("0 1 0 0","0 0 1 0","0 0 0 2","0 0 0 -1","0 0 0","0 0 0 00"):
            with self.assertRaises(ValueError):
                v2.header(line(suffix=suffix))
        with self.assertRaises(ValueError):
            v2.validate(meta(stop_on_retransmit=1))

    def test_versions(self):
        canonical = "f25-v1 0 4096 7 7 0 0 0 0 1 64\n"
        with self.assertRaises(ValueError):
            v2.header(canonical)
        with self.assertRaises(ValueError):
            v2.v1.header(line(4096))
        a = v2.v1.decode(RAW,v2.v1.header(canonical))
        b = v2.decode(RAW,v2.header(line(4096,0,"0 1 64 1")))
        self.assertEqual(a | {"meta":b["meta"], "schema":b["schema"]},b)
        self.assertEqual(b["schema"],"eth06-f25-port-v2")
        self.assertEqual(b["stop_mode"],"manual_before_tail")

    def test_manual_full(self):
        extra = b"".join(example.row(400+i,1,poll=1,irq=i+2) for i in range(100))
        second = b"".join(example.row(510+k,k,poll=1,irq=101,length=900,segments=1)
                          for k in (6,7))
        blob = RAW+extra+second
        r = v2.decode(blob,meta(109,capacity=524288))
        self.assertEqual(r["stop_mode"],"manual")
        self.assertFalse(r["meta"]["trigger"])
        self.assertEqual(r["retransmit_pairs"],[[5,6],[107,108]])
        self.assertEqual([r["events"][i]["error"] for i in (6,108)],[-11,0])
        self.assertTrue(v2.export(r,receiver=False,error_ns=1)["local_complete"])
        self.assertFalse(r["fit_allowed"])
        with self.assertRaises(ValueError):
            v2.decode(blob,meta(109,stop_on_retransmit=True,trigger=True))

    def test_auto(self):
        with self.assertRaises(ValueError):
            v2.decode(RAW,meta(stop_on_retransmit=True))
        tail = b"".join(example.row(400+i,1,poll=1,irq=i+2) for i in range(64))
        r = v2.decode(RAW+tail,meta(71,stop_on_retransmit=True,trigger=True))
        self.assertEqual(r["stop_mode"],"unknown_at_tail_zero")
        with self.assertRaises(ValueError):
            v2.decode(RAW+tail,meta(71,stop_on_retransmit=True,trigger=True,tail_remaining=1))

    def test_manual_incomplete(self):
        for blob,m in ((RAW[:-32],meta(6)),(RAW,meta(unanchored=1))):
            r = v2.decode(blob,m)
            self.assertFalse(v2.export(r,receiver=False,error_ns=1)["local_complete"])
        for blob,m in ((RAW[:-1],meta()),(RAW,meta(errors=1)),(RAW,meta(lost=2)),
                       (RAW[:-32]+example.row(340,7,1,1,length=1449,segments=1),meta())):
            with self.assertRaises(ValueError):
                v2.decode(blob,m)

    def test_linear_lost(self):
        blob = RAW+b"".join(example.row(400+i,1,poll=1,irq=i+2) for i in range(4089))
        r = v2.decode(blob,meta(4100,saved=4096,lost=4))
        self.assertEqual(r["edges"]["lost_after"],4)
        self.assertFalse(v2.export(r,receiver=False,error_ns=1)["local_complete"])

    def test_inner_requires_real_trigger(self):
        d = inner_example.case()
        d["meta"]["stop_on_retransmit"] = True
        self.assertIsNotNone(inner.interior(**inner_example.seal(d),decoder=v2))
        d["meta"].update(stop_on_retransmit=False,trigger=False,tail_remaining=0)
        r = v2.decode(d["raw"],d["meta"])
        self.assertEqual(r["edges"]["lost_before"],307)
        self.assertFalse(v2.export(r,receiver=False,error_ns=1)["local_complete"])
        self.assertIsNone(inner.interior(**inner_example.seal(d),decoder=v2))
