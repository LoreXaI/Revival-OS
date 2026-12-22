# SPDX-License-Identifier: GPL-2.0-or-later
import unittest
from . import compact, resume
from .test_compact import fixture


class TestResume(unittest.TestCase):
    def setUp(self):
        self.rows = fixture()
        self.pins = [r["manifest_sha256"] for r in self.rows[:4]]
        self.stop = dict(before_dispatch=True, independent_return=True, profile_preserved=True,
                         frames=0, gets=0, payloads=0, completed=4, position=[3, 1],
                         failed_manifest="a"*64, recovery_manifest="b"*64)

    def test_exact_suffix(self):
        suffix = resume.remaining(self.pins, self.stop)
        self.assertEqual(len(suffix), 8)
        self.assertEqual("".join(s[2] for s in suffix), "BABAABBA")
        self.assertEqual(resume.complete(self.rows, self.pins, self.stop), compact.replay(self.rows))

    def test_stop(self):
        for key in self.stop:
            altered = self.stop.copy()
            del altered[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                resume.remaining(self.pins, altered)
        for d in (dict(frames=1), dict(payloads=1), dict(gets=1), dict(gets=False),
                  dict(independent_return=False), dict(before_dispatch=False),
                  dict(profile_preserved=False), dict(position=[3, 2]),
                  dict(failed_manifest=self.pins[0]), dict(completed=2)):
            with self.subTest(d=d), self.assertRaises(ValueError):
                resume.remaining(self.pins, {**self.stop, **d})
        with self.assertRaises(ValueError):
            resume.remaining(self.pins[:3], dict(self.stop, completed=3))

    def test_no_replacement_or_partial(self):
        for rows in (self.rows[:4], self.rows[4:], self.rows[::-1]):
            with self.assertRaises(ValueError):
                resume.complete(rows, self.pins, self.stop)
        for i in (0, 9):
            edited = fixture()
            edited[i]["manifest_sha256"] = "a"*64 if i else "c"*64
            with self.assertRaises(ValueError):
                resume.complete(edited, self.pins, self.stop)
