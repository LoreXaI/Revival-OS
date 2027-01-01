"""Small public fixtures. The 1.91 images are only needed for transitions.py."""
from dataclasses import replace
import unittest

from .transitions import ERASE, State, admitted, blocks, changed, reject_mixtures, rescue, route, sequence


class Replay(unittest.TestCase):
    def setUp(self):
        self.h3 = State((b"h"*ERASE,)*7, (b"r"*ERASE,)*36, (b"ABCD", b"wxyz"))
        self.tx = replace(self.h3, kernel=(b"t"*ERASE,)*7)
        self.rx = replace(self.h3, kernel=(b"x"*ERASE,)*7, p1=(b"ABCD", b"abcd"))

    def test_partial_usb(self):
        events = list(sequence(self.tx, "p1", self.rx.p1, False))
        self.assertEqual(["partial", "block"], [phase for phase, _ in events])
        self.assertEqual((b"ABCD", b"abyz"), events[0][1].p1)
        self.assertEqual(self.rx.p1, events[1][1].p1)
        for _, actual in events:
            self.assertFalse(admitted(actual, self.rx, complete=True, readback=actual))
            self.assertEqual(self.h3, rescue(actual, self.h3))

    def test_torn_kernel(self):
        actual = list(sequence(self.h3, "kernel", self.tx.kernel, True))
        self.assertEqual(21, len(actual))
        self.assertEqual(b"\xff"*ERASE, actual[0][1].kernel[0])
        self.assertEqual(b"t"*(ERASE//2)+b"\xff"*(ERASE//2), actual[1][1].kernel[0])
        for _, partial in actual[:-1]:
            self.assertFalse(admitted(partial, self.tx, complete=True, readback=partial))
        self.assertEqual(self.tx, actual[-1][1])
        self.assertFalse(admitted(self.tx, self.tx, complete=False, readback=self.tx))
        self.assertFalse(admitted(self.tx, self.tx, complete=True, readback=self.h3))
        self.assertTrue(admitted(self.tx, self.tx, complete=True, readback=self.tx))

    def test_qts_replaces_mtd2(self):
        for early in (False, True):
            via_vendor = route(self.tx, self.rx, self.h3, vendor=True, usb_first=early)
            nominal = route(self.tx, self.rx, self.h3, vendor=False, usb_first=early)
            self.assertNotIn("root_erased", nominal["boundaries"])
            self.assertEqual(72, via_vendor["boundaries"]["root_erased"])
            self.assertEqual(14, via_vendor["boundaries"]["kernel_block"])
            self.assertEqual(1, via_vendor["boundaries"]["p1_block"])
            self.assertEqual(23, nominal["interrupted_recovery_cases"])

    def test_negative(self):
        self.assertEqual(46, reject_mixtures({"H3":self.h3, "TX":self.tx, "RX":self.rx}))
        with self.assertRaises(ValueError):
            rescue(replace(self.tx, protected=("changed",)), self.h3)
        with self.assertRaises(ValueError):
            route(self.h3, replace(self.tx,root=()), self.h3, vendor=False, usb_first=False)

    def test_geometry(self):
        self.assertEqual([1], changed(self.h3.p1, self.rx.p1))
        self.assertEqual(self.rx.p1, tuple(blocks(b"ABCDabcd", 4, self.h3.p1)))
        with self.assertRaises(ValueError):
            list(blocks(b"AB", 4))
        with self.assertRaises(ValueError):
            changed(self.tx.kernel, self.tx.p1)
