# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent controls for the optional direct SATA route on the shared clock."""
import unittest

if __package__:
    from . import bridge, shared, six_ports, test_shared
    from .audit import dma
else:
    import bridge, shared, six_ports, test_shared
    from audit import dma
from k6.common import canonical, digest


class SixPorts(unittest.TestCase):
    def test_existing_matrix_and_inactive_soc(self):
        src = test_shared.case()
        self.assertEqual(digest(canonical(shared.matrix(src))),
                         "ee272544653c0f12e8267ae1f44a023790b85cc63a2f791d2615e343eef36cb8")
        old = shared.simulate(src)[0]
        self.assertEqual(digest(canonical(old)),
                         "469be5c203bf6971b8aa581f37123ee81680c5b6047219f075d86ebc9a889f75")
        src["members"] += ["x", "y"]
        dual = shared.simulate(src, soc_members=["x", "y"])[0]
        self.assertEqual(dual.pop("storage_soc")["offered"], 0)
        self.assertEqual(dual.pop("orion")["callbacks"]["21"], 0)
        self.assertEqual(dual, old)

    def test_simultaneous_bank_with_two_retires_per_controller(self):
        src = test_shared.case(sizes=(), ops=())
        src["members"] = list("abcd")
        # 290 us media. PCIe adds 1 us bridge plus 2 us Orion, SoC and MAC only 2 us.
        for i, member in enumerate(src["members"]):
            t = 0 if i < 2 else 1000
            src["events"].append(dict(id=i, member=member, op="read", sectors=8, fua=False,
                                      submit=t, complete=t))
        src["frames"] = [dict(t_ns=291000, direction="tx", length=80)]
        src["jobs"][0].update(end_ns=293000, get_end_ns=293000)
        row = shared.simulate(src, soc_members=["c", "d"])[0]
        self.assertEqual(row["orion"]["entries"], 1)
        self.assertEqual(row["orion"]["callbacks"], {"9": 1, "11": 1, "21": 1})
        self.assertEqual(row["pending_at_end"]["member"], 4)
        self.assertEqual(row["observed"]["cpu_busy_ns"], 0)
        self.assertEqual([row[k]["completed"] for k in ("storage", "storage_soc")], [2, 2])
        self.assertLess(row["storage_soc"]["finish_ns"], row["storage"]["finish_ns"])
        self.assertEqual(row["total"]["irq_off_ns"],
                         bridge.parameters()["irq_entry"] + sum(row["orion"]["handler_ns"].values()))

    def test_soc_alone_fua_and_explicit_flush(self):
        src = test_shared.case(sizes=(), ops=("write", "read", "flush", "write", "read"))
        src["events"][3]["fua"] = False
        src["events"].append(dict(id="flush", member="a", op="flush", sectors=0,
                                  fua=False, submit=0, complete=0))
        device = bridge.Storage(src["members"], bridge.parameters(), kind="soc")
        original = device.simulate(src["events"])
        self.assertEqual(device.hc.persisted, 2)
        self.assertEqual((device.hc.issued, device.hc.flushes), (4, 3))
        for field in ("cpu_ns", "irq_off_ns"):
            original.pop(field)
        row = shared.simulate(src, soc_members=src["members"])[0]
        self.assertEqual(row["storage_soc"], original)
        self.assertEqual(row["orion"]["callbacks"]["9"], 0)
        self.assertEqual(row["memory"]["requests"], 4)

    def test_six_port_progress_and_cross_wait(self):
        src = six_ports.workload(6)
        obs = dma.Observer(src["jobs"])
        row = shared.simulate(src, bandwidth=256, quantum=4096,
                              soc_members=("d4","d5"), observe=obs)[0]
        obs.check(row)
        waits = obs.result()["drained"]["wait_by_client_server_ns"]
        self.assertGreater(waits["sata_soc"]["sata"], 0)
        self.assertGreater(waits["sata"]["sata_soc"], 0)
        for key, owner, n in (("storage","sata",4), ("storage_soc","sata_soc",2)):
            ledger = row[key]
            self.assertEqual((ledger["completed"], ledger["flushes"], ledger["fua"]),
                             (54*n, 18*n, 9*n))
            self.assertEqual(row["memory"]["by_owner"][owner]["completed"], 36*n)
            self.assertEqual(ledger["bytes"], 36*n*65536)
        self.assertEqual(row["nic"]["drops"], 0)
        self.assertEqual(row["nic"]["refill_success"], 360)

    def test_invalid_assignments_and_request(self):
        src = six_ports.workload(6)
        for bad in ((), ("d0", "d0"), ("x", "d2"), ("d1", "d2", "d3"), {"d4", "d5"}):
            with self.assertRaises(ValueError):
                shared.simulate(src, soc_members=bad)
        src["events"][4]["fua"] = True
        with self.assertRaises(ValueError):
            shared.simulate(src, soc_members=["d4", "d5"])

    def test_cesa_irq_not_billed_to_orion(self):
        src = test_shared.case()
        row = shared.simulate(src, "cesa", 256, 4096, soc_members=["a"])[0]
        bank = row["orion"]
        handlers = bank["entries"] * bridge.parameters()["irq_entry"] + sum(bank["handler_ns"].values())
        self.assertGreater(row["producers"]["irq_ns"], 0)
        self.assertEqual(row["total"]["irq_off_ns"], handlers + row["producers"]["irq_ns"])


if __name__ == "__main__":
    unittest.main()
