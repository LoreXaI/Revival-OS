# SPDX-License-Identifier: GPL-3.0-or-later
"""Lightweight checks on the two published, independent storage observations."""
import unittest

from mem02.storage import extract as s


class Storage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = s.extract()

    def test_bus(self):
        p = self.report["physical"]
        rows = p["sata"]
        self.assertEqual(len(rows), 12)
        self.assertEqual([r["global_irq35_MiB"] for r in rows], [1]+[2]*11)
        self.assertTrue(all(r["sectors"]["member1"] == 0 for r in rows))
        self.assertTrue(all(r["global_irq25_26"] == [0,0] for r in rows))
        self.assertEqual(set(p["copy_cpu_ns_B"]["4096"]), {"0/0","0/1","1/1"})
        self.assertEqual(len(p["chase_cpu_ns_access"]), 11)
        self.assertFalse(self.report["fit_allowed"])

    def test_no_spurious_balance(self):
        rows = s.read("bus-v1/matrix.json")
        next(r for r in rows["samples"] if r["id"]=="sata-r1")["sectors"]["member1"] += 1
        with self.assertRaisesRegex(ValueError, "sectors"):
            s.sata(rows)

    def test_members_once(self):
        replay = self.report["emulated"]
        boot = replay["boot"]
        self.assertEqual((boot["requests"], boot["flushes"], boot["fua"]), (3404,132,110))
        self.assertEqual(boot["read_B"] + boot["write_B"], 309422080)
        self.assertEqual(boot["length_in_copy_grid_B"], 199*4096)
        self.assertEqual(replay["jobs"]["pre"]["get_submit_subset"]["requests"], 0)
        self.assertEqual(replay["jobs"]["post"]["get_submit_subset"]["read_B"], 3932160)

    def test_sequence_and_join(self):
        base = s.read("core-v1/members.json.gz")
        reference = s.read("net-v1/results.json")["recheck"]["probes"]["jobs"]
        reference["pre"]["members"]["sdb"]["read_sectors"] += 1
        with self.assertRaisesRegex(ValueError, "net-v1"):
            s.replay(base,reference,set())
        base["events"].pop(0)
        with self.assertRaisesRegex(ValueError, "sequence"):
            s.replay(base,reference,set())

    def test_64k_boundaries(self):
        for size in (1, 512, 4096, 65535, 65536, 65537, 131072, 1048576):
            for addr in (0, 1, 4096, 61440, 65535):
                left, offset, count = size, addr, 0
                while left:
                    n = min(left, 65536-offset)
                    left -= n
                    offset = (offset+n) % 65536
                    count += 1
                self.assertEqual(s.eprds(size,addr), count)

    def test_geometry_does_not_infer_bus_addresses(self):
        def read_at(lba):
            return s.geometry([["r","sdb","read",lba,8,False,0,1]], {4096})
        aligned, shifted = read_at(0), read_at(1)
        self.assertEqual(aligned["hypothetical_round_out_4KiB_extra_B"], 0)
        self.assertEqual(shifted["hypothetical_round_out_4KiB_extra_B"], 4096)
        self.assertEqual(aligned["hypothetical_single_sg_eprds_by_residue"],
                         shifted["hypothetical_single_sg_eprds_by_residue"])


if __name__ == "__main__":
    unittest.main()
