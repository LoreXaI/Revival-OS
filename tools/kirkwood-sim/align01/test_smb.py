# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .smb import slots, pull, check_archives, study, CPU


class TestSMB(unittest.TestCase):
    def test_archives(self):
        data = check_archives()
        self.assertEqual(len(data['arm926']),10)
        self.assertEqual(len(data['physical']),12)

    def test_ceil_and_limit(self):
        self.assertEqual([slots(c,0) for c in [4,960,1920,8192]], [256,18,9,2])
        self.assertEqual(slots(8192,8193),2)
        with self.assertRaises(ValueError):
            slots(0,0)

    def test_window_and_credits(self):
        self.assertEqual(pull(8192,64)['reads'],33)
        self.assertEqual(pull(8192,64)['peak'],1)
        self.assertEqual(pull(8192,credits=16)['reads'],264)
        self.assertEqual(pull(8192,large_mtu=False)['reads'],4224)
        self.assertEqual(pull(1024,credits=1,size=65)['reads'],2)

    def test_drain(self):
        ref = pull(8192)
        self.assertEqual(ref,pull(8192,budget=8192))
        delay = pull(8192,budget=256)
        self.assertGreater(delay['first'],ref['first'])
        self.assertLess(delay['second'],ref['first'])
        self.assertEqual(ref['held'],delay['held'])
        self.assertEqual(pull(1024,1024),pull(1024,1024,budget=0))
        with self.assertRaises(ValueError):
            pull(1024,budget=0)

    def test_total_rate(self):
        for cpu in CPU.values():
            self.assertLessEqual(pull(1024,cpu=cpu)['rate'],1000/cpu)
            self.assertTrue(study(cpu)['frontier'])
