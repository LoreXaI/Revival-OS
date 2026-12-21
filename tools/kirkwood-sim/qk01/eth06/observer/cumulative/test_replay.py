"""Mutation tests for the public cumulative guest projection."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from .replay import replay


class TestArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[6]
        path = root / 'wiki/docs/testing/evidence/eth06/smb-block-v1/sessions.json'
        cls.rows = json.loads(path.read_bytes())

    def test_matrix(self):
        report = replay(self.rows)
        self.assertEqual(report["gets"], 72)
        self.assertIsNone(report["hardware_score"])
        self.assertEqual(report["raw_sessions"], 7)
        self.assertFalse(report["authorizes_load"])

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            replay(self.rows[:-1])

    def test_replace(self):
        with self.assertRaises(ValueError):
            replay(self.rows[:-1] + self.rows[:1])

    def test_session(self):
        for key, value in (("complete", False), ("pid_start_continuity", False),
                           ("provider", "hardware"), ("stopped", False),
                           ("guest_socket_stable", False), ("exited", False)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                rows[-1][key] = value
                replay(rows)

    def test_intermediate_get(self):
        for key, value in (("global_seq", list(range(1,8))), ("sha256", "0"*64),
                           ("recv_order", [5]*7), ("cipher_id", 0), ("bytes", 12),
                           ("sink_ns", [1]*7), ("close_observed_ns", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                rows[-1]["blocks"][3][key] = value
                replay(rows)

    def test_swap_dso(self):
        rows = deepcopy(self.rows)
        rows[-1]["pins"]["dso"] = rows[0]["pins"]["dso"]
        with self.assertRaises(ValueError):
            replay(rows)

    def test_worker(self):
        rows = deepcopy(self.rows)
        rows[-1]["boundaries"][1]["worker"] = "replacement"
        with self.assertRaises(ValueError):
            replay(rows)
