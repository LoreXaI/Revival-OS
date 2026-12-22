# SPDX-License-Identifier: GPL-2.0-or-later
import hashlib
import unittest

if __package__:
    from . import deferred as d
else:
    import deferred as d


def example(i):
    name = hashlib.sha256(str(i).encode()).hexdigest()
    return dict(index=i, identity=name, size=d.SIZE, closed_ns=10*i,
                readback=dict(identity=name, stable=True, sha256=d.ZERO, bytes=d.SIZE,
                              begin_ns=100+2*i, end_ns=101+2*i))


def audit(files, profile="worker", **changes):
    args = dict(terminal_ns=100, custody_ok=True, service_ok=True)
    return d.verdict(profile, files, **{**args, **changes})


class Deferred(unittest.TestCase):
    def setUp(self):
        self.files = [example(i) for i in range(1, 6)]

    def test_reference(self):
        h = hashlib.sha256()
        for _ in range(49):
            h.update(bytes(2**20))
        self.assertEqual(h.hexdigest(), d.ZERO)

    def test_failed_after(self):
        for profile in ("diagnostic", "worker"):
            rows = self.files[:1] if profile == "diagnostic" else self.files
            v = audit(rows, profile, custody_ok=False)
            self.assertTrue(v["integrity_verified"])
            self.assertFalse(v["custody_verified"] or v["diagnostic_accepted"] or v["worker_arm_eligible"])

    def test_nominal(self):
        v = audit(self.files)
        self.assertTrue(v["worker_arm_eligible"])
        self.assertFalse(v["diagnostic_accepted"] or v["fit_allowed"])
        v = audit(self.files[:1], "diagnostic")
        self.assertTrue(v["diagnostic_accepted"])
        self.assertFalse(v["worker_arm_eligible"])
        self.assertFalse(audit(self.files, service_ok=False)["worker_arm_eligible"])

    def test_partial(self):
        self.assertFalse(audit(self.files[:4])["worker_arm_eligible"])
        self.files[-1]["size"] -= 1
        self.assertEqual(audit(self.files)["gets"][-1], "wrong_size")

    def test_readback(self):
        for change in (dict(stable=False), dict(identity="9"*64), dict(bytes=d.SIZE-1),
                       dict(sha256="0"*64), dict(sha256=None)):
            row = example(3)
            row["readback"].update(change)
            v = audit(self.files[:2]+[row]+self.files[3:])
            self.assertTrue(v["custody_verified"])
            self.assertFalse(v["integrity_verified"] or v["worker_arm_eligible"])
            self.assertEqual(v["gets"].count("match"), 4)

    def test_duplicate(self):
        self.files[-1]["identity"] = self.files[0]["identity"]
        with self.assertRaises(ValueError):
            audit(self.files)

    def test_clock(self):
        for terminal in (None, 42, 102, False):
            with self.assertRaises(ValueError):
                audit(self.files, terminal_ns=terminal)

    def test_no_return(self):
        row = dict(example(1), readback=None)
        v = audit([row], "diagnostic", terminal_ns=None, custody_ok=False)
        self.assertEqual(v["gets"], ["pending"])
        self.assertFalse(v["integrity_verified"] or v["diagnostic_accepted"])

    def test_renewal(self):
        sinks = [dict(offset=i*8*2**20, result=n, sink_ns=i+1) for i,n in enumerate(d.SHAPE)]
        self.assertEqual(d.progress(1, sinks, 7, 9, d.SIZE, 0)[-2:], ["P 1 51380224", "OK 1"])
        for bad in (sinks[:-1], sinks[::-1], sinks + sinks[:1],
                    sinks[:-1]+[dict(sinks[-1], result=0)]):
            with self.assertRaises(ValueError):
                d.progress(1, bad, 7, 9, d.SIZE, 0)
        for args in ((6, 9, d.SIZE, 0), (7, 6, d.SIZE, 0),
                     (7, 9, d.SIZE-1, 0), (7, 9, d.SIZE, 1)):
            with self.assertRaises(ValueError):
                d.progress(1, sinks, *args)


if __name__ == "__main__":
    unittest.main()
