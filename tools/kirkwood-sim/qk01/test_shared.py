# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for the shared replay, including independent service progress."""
import unittest
from types import SimpleNamespace

if __package__:
    from . import shared, bridge, net_replay
else:
    import shared, bridge, net_replay

from core.clock import Slice


def case(sizes=(1200, 60), ops=("read", "write", "flush")):
    frames = [dict(t_ns=0, direction="tx" if i % 2 else "rx", length=n)
              for i, n in enumerate(sizes)]
    events = [dict(id=str(i), submit=0, complete=99, member="a" if i % 2 else "b",
                   op=op, sectors=0 if op == "flush" else 128, fua=op == "write")
              for i, op in enumerate(ops)]
    job = dict(id="one", begin_ns=0, end_ns=5000000, smb_B=120000,
               get_start_ns=0, get_end_ns=4000000, read_sizes_B=[120000], recheck_B=65536)
    return dict(members=["a","b"], jobs=[job], frames=frames, events=events)


class SharedTests(unittest.TestCase):
    def test_exact_overlap_and_preemption(self):
        machine = shared.Shared(125, None)
        clock = machine.clock
        clock.pending_detail = dict
        clock.storage = SimpleNamespace(queues=[], media_active=0)
        clock.load = SimpleNamespace(engine_free=0)
        # 128 KiB takes 1 ms. The DMA outlives the original observation.
        end = []
        clock.memory.transfer("rx", 131072, lambda: end.append(clock.now))
        clock.submit("compute", "task", lambda: Slice(500000, 100000, lambda: None))
        clock.at(10000, "irq", lambda: clock.submit(
            "test", "irq", lambda: Slice(50000, 50000, lambda: None)))
        clock.run(300000)
        t = clock.snapshot_times()
        self.assertEqual(end, [1000000])
        self.assertEqual(clock.observed["cpu_dma_overlap_ns"], 300000)
        self.assertEqual(t["cpu_dma_overlap_ns"], 550000)
        self.assertEqual(t["idle_dma_ns"], 450000)
        self.assertEqual(t["cpu_busy_ns"], 550000)
        self.assertEqual(t["irq_off_ns"], 150000)
        self.assertEqual(clock.waits["first_dispatch_ns"], 90000)
        self.assertEqual(clock.waits["preempted_ns"], 50000)
        self.assertEqual(clock.cpu_wait_integral, 140000)
        self.assertEqual(t["neither_ns"], 0)

    def test_mac_control(self):
        source = case(ops=())
        frames = [dict(f, seq=i, service="other", t_us=0)
                  for i, f in enumerate(source["frames"])]
        original = net_replay.replay(frames)["captured"]
        result = shared.simulate(source)[0]
        self.assertEqual(result["total"]["dma_ns"], 0)
        new = result["nic"]
        for k in ("cpu_irq_ns", "irq_off_ns"):
            original.pop(k)
        for k in ("rx","tx"):
            self.assertEqual(new[k].pop("offer_to_completion_p95_ns"), new[k]["p95_ns"])
            self.assertEqual(new[k].pop("serial_wait_ns"), 0)
        self.assertEqual(new, original)

    def test_storage_control_and_fua(self):
        source = case(sizes=())
        original = bridge.Storage(source["members"], bridge.parameters()).simulate(source["events"])
        for k in ("cpu_ns", "irq_off_ns"):
            original.pop(k)
        self.assertEqual(shared.simulate(source)[0]["storage"], original)
        result = shared.simulate(source, bandwidth=125)[0]
        self.assertEqual(result["memory"]["requests"], 2)
        self.assertEqual(result["total"]["dma_ns"], 1000000)
        self.assertEqual(result["storage"]["fua"], 1)
        self.assertEqual(result["storage"]["flushes"], 1)
        self.assertGreater(result["total"]["media_port_sum_ns"], result["total"]["media_ns"])

    def test_same_probe_ids_and_complete_drain(self):
        source = case(sizes=(1514, 76)*160)
        a, wait, _ = shared.simulate(source, "software", 125, 4096)
        b, wait2, _ = shared.simulate(source, "cesa", 125, 4096)
        self.assertEqual(shared.paired(wait, wait2)["n"], 5)
        self.assertEqual(b["memory"]["bytes"], a["memory"]["bytes"])
        self.assertGreater(b["total"]["dma_ns"], a["total"]["dma_ns"])
        self.assertEqual(a["total"]["software_memory_ns"], b["total"]["dma_ns"]-a["total"]["dma_ns"])
        self.assertEqual(b["total"]["software_memory_ns"], 0)
        self.assertEqual(b["total"]["engine_ns"], b["producers"]["engine_ns"])
        self.assertEqual(b, shared.simulate(source, "cesa", 125, 4096)[0])
        self.assertGreater(b["drain_ns"], 0)
        self.assertEqual(b["nic"]["drops"], 0)
        self.assertEqual(b["nic"]["refill_success"], 160)
        with self.assertRaises(ValueError):
            shared.paired(wait, {})

    def test_drain_includes_timers_and_engine_without_cpu(self):
        for mode, sizes, end in (("none", (1514,), 10000), ("cesa", (), 1000000)):
            src = case(sizes=sizes, ops=())
            src["jobs"][0].update(end_ns=end, get_end_ns=end, recheck_B=0)
            r = shared.simulate(src, mode, 256)[0]
            self.assertGreater(r["drain_ns"], 0)
            pending = r["pending_at_end"]
            self.assertEqual(pending["cpu"] + pending["memory"] + pending["member"], 0)
            if mode == "none":
                self.assertEqual(pending["frames"]["rx"], 1)
            else:
                self.assertEqual(pending["engine"], 1)
                self.assertGreater(pending["producer_units"], 0)

    def test_overflow_is_visible(self):
        r = shared.simulate(case(sizes=(1514, 64)*600))[0]
        self.assertGreater(r["nic"]["drops"], 0)
        for k in ("tx","rx"):
            row = r["nic"][k]
            self.assertEqual(row["completed"]+row["dropped"], 600)
            self.assertEqual(row["pending"], 0)


if __name__ == "__main__":
    unittest.main()
