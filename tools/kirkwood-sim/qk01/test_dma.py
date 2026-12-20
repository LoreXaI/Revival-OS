# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive observation must preserve event order and core-v1 results."""
import unittest
from types import SimpleNamespace
if __package__:
    from .audit import dma
    from . import shared, test_shared
else:
    from audit import dma
    import shared, test_shared


def run(owners, mode="cesa", quantum=None, start=0, stop=62500):
    m = shared.Shared(125, quantum)
    clock = m.clock
    clock.pending_detail = dict
    clock.storage = SimpleNamespace(queues=[], media_active=0)
    clock.load = SimpleNamespace(mode=mode, engine_free=0, engine_queue=[])
    obs = clock.observe = dma.Observer([dict(id="read", smb_B=1,
                                            get_start_ns=start, get_end_ns=stop)])
    for name in owners:
        clock.memory.transfer(name, 4096, lambda: None)
    clock.at(1000, "noop", lambda: None)
    clock.run(62500)
    obs.check(dict(total=clock.snapshot_times(), memory=clock.memory.summary(),
                   producers=dict(mode=mode, queue_wait_ns=0)))
    return obs.result()["get"]["read"]


class Resources(unittest.TestCase):
    def test_peripheral_and_internal_contention(self):
        for owners, victim, holder in [(("rx","tx"),"ethernet","ethernet"),
                                       (("sata","sata"),"sata","sata"),
                                       (("sata","tx"),"ethernet","sata")]:
            row = run(owners)
            self.assertEqual(row["wait_by_client_server_ns"][victim][holder], 31250)
            self.assertEqual(row["other_device_wait_ns"], 31250 if victim != holder else 0)
            self.assertEqual(row["queued_wall_ns"], 31250)
            self.assertEqual(row["idle_dma_runs"], 1)
            self.assertEqual(row["contiguous_slots"]["50"], 1)

    def test_software_is_not_dma(self):
        row = run(("smb","rx"), "software")
        self.assertEqual(row["other_user_wait_ns"], 31250)
        self.assertEqual(row["other_device_wait_ns"], 0)
        self.assertEqual(row["idle_dma_total_ns"], 31250)
        self.assertEqual(row["contiguous_slots"]["50"], 0)

    def test_clip_and_conserve_grants(self):
        for q in (None, 1024, 701):
            a = run(("sata","tx"), quantum=q, stop=31417)
            b = run(("sata","tx"), quantum=q, start=31417)
            self.assertEqual(a["bytes"] + b["bytes"], 8192)
            self.assertEqual(b["idle_dma_total_ns"], 62500-31417)
            self.assertEqual(a["high_ms"] + b["high_ms"], 0)
        self.assertEqual(run(("tx",), stop=15625)["bytes"], 2048)

    def test_queue_time_with_two_waiters(self):
        r = run(("tx","sata","smb"))
        self.assertEqual(r["queued_wall_ns"], 62500)
        self.assertEqual(r["other_device_wait_ns"], 93750)

    def test_passive_matrix(self):
        p = test_shared.case()
        obs = {k:dma.Observer(p["jobs"]) for k in dma.FINITE}
        actual = shared.matrix(p, observers=obs)
        self.assertEqual(actual, shared.matrix(p))
        for key, o in obs.items():
            o.check(actual["scenarios"][key])
