"""Contract boundaries independent of the private ARM images."""
import unittest
from copy import deepcopy

import bridge
from bridge.network import COUNTERS, GAUGES, validate, correlate, host_job
from k6.common import canonical, digest
from net_guest import DumpGuard, HOST_CLIENT
from qk import plan


class Network(unittest.TestCase):
    def setUp(self):
        self.plan = plan("raid1-full", "local")
        self.windows = {"done": [0,100]}
        self.frames = [dict(seq=0, t_us=0, length=64, service="other", direction="rx",
                            destination="broadcast", l2="arp", oversize=False)]
        self.nic = dict(begin=dict(hi_ns=20, lo_ns=19, index=1), end=dict(hi_ns=81, lo_ns=80, index=1),
                        initial=dict.fromkeys(COUNTERS|GAUGES, 1), final=dict.fromkeys(COUNTERS|GAUGES, 2))
        self.obs = dict(nic=self.nic, nfs_submit_ns=25, nfs_join_ns=70)
        self.net = dict(version="qk-net-v1", frames=self.frames,
                        pcap_sha256="0"*64, frame_count=1, frames_sha256=digest(canonical(self.frames)),
                        snaplen=64, clock="qemu_virtual_relative_us")
        self.sample = dict(guest=dict(network=self.net), storage=dict(members=["sdb"]),
                           events=[dict(id="r1", submit=26, complete=99, op="read", sectors=8, member="sdb")],
                           services=[dict(id="nfs", phase="done", nfs="free", smb_read_B=None, bytes=100,
                                          observations=self.obs)])

    def test_silent_local_nfs_and_late_completion(self):
        validate(self.plan, self.sample, self.windows)
        c = correlate(self.sample, {"r1": 222})
        self.assertEqual(c["unassigned_frames"], 1)
        member = c["jobs"]["nfs"]["members"]["sdb"]
        self.assertEqual((member["submitted"], member["completed_in_window"], member["modeled_retired"]),
                         (1, 0, 1))
        self.plan.update(network="host", clients={"nfs":HOST_CLIENT})
        with self.assertRaisesRegex(ValueError, "missing NIC"):
            validate(self.plan, self.sample, self.windows)

    def test_bad_receipts(self):
        for edit in (lambda: self.net.update(frame_count=2),
                     lambda: self.nic["end"].update(index=2),
                     lambda: self.nic["initial"].update(eth0_rx=3),
                     lambda: self.frames[0].update(length=999)):
            original = deepcopy(self.sample)
            edit()
            with self.assertRaises(ValueError):
                validate(self.plan, self.sample, self.windows)
            self.setUp()
            self.assertEqual(original, self.sample)

    def test_host_overlap(self):
        job = dict(smb_read_B=122880, nfs="free", sha256="1"*64, bytes=100)
        details = dict(client="libnfs.so.14", library_sha256="a"*64, sha256="1"*64, read_B=100,
                       write_B=100, pause_ms=0, start_ns=26, read_start_ns=40, read_end_ns=50, end_ns=60)
        self.obs.update(nfs_host=details, nfs_protocol="NFSv3 TCP host usernet", nfs_clock="host_monotonic_ns",
                        overlap_observed=True, get=dict(start_ns=49, end_ns=51))
        host_job(job, self.obs)
        self.obs["get"]["start_ns"] = 50
        with self.assertRaisesRegex(ValueError, "overlap"):
            host_job(job, self.obs)

    def test_probe_error(self):
        guard = DumpGuard()
        guard.write("network dump wri")
        guard.write("te error")
        self.assertTrue(guard.failed)
        self.assertFalse(DumpGuard().failed)

    def test_historical_profile_is_unmodified(self):
        self.assertNotIn("network", plan("raid1-fast"))
        self.assertNotIn("network", bridge.replay(bridge.fixture()))
        with self.assertRaises(ValueError):
            plan("single", "host")
        with self.assertRaises(ValueError):
            plan("raid1-fast", "local", True)
