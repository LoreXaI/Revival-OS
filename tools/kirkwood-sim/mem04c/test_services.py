# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from mem04c import services as s


class Services(unittest.TestCase):
    def test_limit(self):
        for k, expected in ((16384, 8), (514616, 64), (524284, 64), (524288, 128)):
            self.assertEqual(s.nfsd_limit(k), expected * 1024)
        with self.assertRaises(ValueError):
            s.nfsd_limit(514617)

    def test_pipe(self):
        self.assertEqual(s.pipe_rounds(s.MIB), 16)
        self.assertEqual(s.pipe_rounds(s.MIB, offset=1), 17)
        self.assertEqual(s.pipe_rounds(65536, slots=2), 8)
        with self.assertRaises(ValueError):
            s.pipe_rounds(65536, slots=0)

    def test_historical(self):
        rows = s.historical()
        self.assertEqual(set(rows), set("NDUH"))
        self.assertEqual(rows["H"]["all_md_read_sectors"], 0)
        self.assertEqual(rows["H"]["ops"], 15936)
        for row in rows.values():
            self.assertEqual(row["rx_per_op_B"], 65664)
            self.assertEqual(row["nominal_less_verified_B"], s.MIB)

    def test_cold(self):
        data = s.report()
        self.assertEqual(
            {a["fills_min"] for a in data["conditional_1MiB_splice"]}, {16}
        )
        table = data["conditional_cold_8MiB_by_read_KiB"]
        self.assertEqual(table["8192"]["N"]["first_KiB"], 1280)
        self.assertEqual(table["1024"]["N"]["disjoint"], 16)
        self.assertEqual(table["1024"]["N"], table["1024"]["S"])
        self.assertGreater(
            table["120"]["N"]["contiguous"], table["120"]["S"]["contiguous"]
        )

    def test_probe(self):
        samples = s.report()["observed_pages_inside_then_total"]
        self.assertEqual(samples["host"]["map_random"]["0"], [[2, 2]] * 2)
        self.assertEqual(samples["host"]["map_random"]["1"], [[256, 256]] * 2)
        self.assertEqual(samples["arm"]["map"]["2"], [[0, 0]] * 2)
        data = s._source("services_arm.txt").decode()
        with self.assertRaises(ValueError):
            s.reduce_probe(data.replace(" 0 49 64", " 1 49 64", 1))
        with self.assertRaises(ValueError):
            s.reduce_probe(data + "0 0 0 0 0 0\n")
