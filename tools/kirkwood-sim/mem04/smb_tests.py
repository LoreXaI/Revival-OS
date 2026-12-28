# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from the simulator root with python3 -B -m unittest mem04.smb_tests."""

import unittest

from . import smb


def call(offer, accepted, error=0):
    return {"offer": offer, "accepted": accepted, "errno": error}


class TestSamba(unittest.TestCase):
    def test_partial(self):
        calls = [call(1048712, 46336), call(1002376, -1, 11), call(1002376, 1002376)]
        self.assertEqual(smb.split_calls(iter(calls), 1048712), calls)

    def test_missing_suffix(self):
        for calls in (
            [call(1048712, 46336)],
            [call(1048712, 46336), call(1048712, 1048712)],
            [call(1048712, -1, 4)],
            [call(1048712, 1048713)],
        ):
            with self.assertRaises(ValueError):
                smb.split_calls(iter(calls), 1048712)

    def test_pending(self):
        row = {"short": [[129, 129], [1048841, 360]], "frames": 726}
        ends = smb.stream(row, 1048841)
        self.assertEqual(ends[1048841], 360)
        self.assertEqual(ends[129], 129)
        row["short"][0][0] += 1
        with self.assertRaises(ValueError):
            smb.stream(row, 1048841)


class TestPlain(unittest.TestCase):
    def test_domain_and_estimator(self):
        from . import plain

        for arm, index in (("A", 1), ("B", 2)):
            base = {
                k: 0
                for k in (
                    "cpu_user",
                    "cpu_nice",
                    "cpu_system",
                    "cpu_irq",
                    "cpu_softirq",
                    "eth0_rx_err",
                    "eth0_tx_err",
                    "eth0_rx_drop",
                    "eth0_tx_drop",
                    "MemAvailable_KiB",
                )
            }
            obs = {
                "index": index,
                "arm": arm,
                "runner": plain.source_hash(),
                "initial_wmem_max": 180224,
                "wmem_max": plain.MIB,
                "begin": base,
                "end": dict(base, cpu_user=5),
            }
            service = {
                "cap_B": 8388608,
                "dialect": "SMB3.1.1",
                "encrypted": True,
                "hashes": {"smbd": smb.SMBD, "effective_config": plain.CONFIG[arm]},
            }
            first = {
                "short": [[129, 129], [1048841, 360]],
                "frames": 726,
                "elapsed_ns": 200000000,
                "first_us": 2,
                "last_us": 50,
                "pending": 1,
            }
            other = {
                "short": [[1048712, 360]],
                "frames": 725,
                "elapsed_ns": 100000000,
                "first_us": 3,
                "last_us": 10,
                "pending": 0,
            }
            last = {
                "short": [[152, 152]],
                "frames": 1,
                "elapsed_ns": 900000000,
                "first_us": 5,
                "last_us": 5,
                "pending": 0,
            }
            case = {
                "socket": obs,
                "service": service,
                "reads": [first] + [other] * 5 + [last],
            }
            row = plain.inspect(case, index)
            self.assertEqual(
                (row["pending"], row["elapsed_ms"], row["busy_ms"], row["p95_ms"]),
                (1, 700, 50, 200),
            )
            self.assertEqual(row["MiB_s"], 6000 / 700)
            obs["end"]["eth0_tx_drop"] = 1
            self.assertFalse(plain.inspect(case, index)["clean"])
            obs["calls"] = []
            with self.assertRaises(ValueError):
                plain.inspect(case, index)
