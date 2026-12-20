"""Small projection tests independent of archived guest captures."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import bridge
from core_inputs import project
from receipts import receipts


def projection_fixture():
    """Only fields consumed *after* validation, never a guest attestation."""
    frames = [dict(t_us=t, direction="rx", length=64+i, service="other")
              for i, t in enumerate([0, 9000, 9000, 9001, 9003, 9004])]
    for frame in frames[1:3]:
        frame.update(direction="tx", service="smb", length=32776 + 54)
    net = dict(version="qk-net-v1", frames=frames, frames_sha256="1"*64)
    events = [dict(id="sdb-00001", member="sdb", sector=0, sectors=0, op="flush",
                   clock="host", status="ok", fua=False, submit=105, complete=4500)]
    get = dict(start_ns=500, end_ns=2100, chunks_B=[65536], short_response_B=16)
    services = [
        dict(id="pre", phase="before", bytes=65552, smb_read_B=122880, observations=dict(
            get=get, recheck=dict(file_B=25165840),
            nic=dict(begin=dict(index=1, hi_ns=200), end=dict(index=4, lo_ns=2300)))),
        dict(id="nfs", phase="done", bytes=65552, smb_read_B=None, observations=dict(
            nic=dict(begin=dict(index=5, hi_ns=2400), end=dict(index=5, lo_ns=3400))))]
    sample = dict(storage=dict(members=["sdb"], receipts=receipts(events)), events=events,
                  guest=dict(network=net, phase_windows=dict(boot=[100, 150])), services=services)
    return dict(guest=sample, scenario=dict(network="local"), digest="0"*64,
                run=dict(acquisition_sha="2"*40, id="private_identity"))


class Projection(TestCase):
    def test_validate_first(self):
        packet = bridge.fixture()
        with self.assertRaisesRegex(ValueError, "qk-net-v1"):
            project(packet, "early")
        packet["digest"] = "0"*64
        with self.assertRaisesRegex(ValueError, "packet digest"):
            project(packet, "early")
        with self.assertRaisesRegex(ValueError, "unknown burst"):
            project(packet, "stretch")

    @patch.object(bridge, "validate")
    def test_alignments(self, validate):
        packet = projection_fixture()
        original = deepcopy(packet)
        for alignment, first in (("early", 400), ("center", 799), ("late", 1199)):
            result = project(packet, alignment)
            self.assertEqual([f["t_ns"] for f in result["frames"]], [first, first, first + 1000])
            self.assertEqual([f["seq"] for f in result["frames"]], [0, 1, 2])
            self.assertEqual(result["excluded_frames"], 3)
            self.assertEqual(result["excluded_B"], 64 + 68 + 69)
            self.assertEqual(result["captured_B"], sum(f["length"] for f in original["guest"]["guest"]["network"]["frames"]))
            self.assertFalse(result["fit_allowed"])
            self.assertNotIn("private_identity", str(result))
            job, nfs = result["jobs"]
            self.assertEqual((job["begin_ns"], job["end_ns"]), (100, 2200))
            self.assertEqual((job["get_start_ns"], job["get_end_ns"]), (400, 2000))
            self.assertEqual(job["read_sizes_B"], [65536, 16])
            self.assertEqual(job["smb_B"], 65552)
            self.assertEqual(job["placement"], dict(unconstrained=1100, admissible=800,
                                                    ranges=1, shift_ns=first-100))
            self.assertEqual(job["recheck_start_ns"], 400)
            self.assertEqual(job["recheck_B"], 25165840)
            self.assertEqual(nfs["frame_begin"], nfs["frame_end"])
            self.assertEqual(nfs["read_sizes_B"], [])
            self.assertEqual(nfs["smb_B"], 0)
            self.assertIsNone(nfs["get_start_ns"])
            self.assertIsNone(nfs["get_end_ns"])
            self.assertEqual(result["events"], [dict(packet["guest"]["events"][0],
                                                     submit=5, complete=4400)])
        self.assertEqual(validate.call_count, 3)
        self.assertEqual(packet, original)

    @patch.object(bridge, "validate")
    def test_incompatible_projection(self, _):
        packet = projection_fixture()
        sample = packet["guest"]
        sample["guest"]["network"]["frames"][3]["t_us"] = 9003
        with self.assertRaisesRegex(ValueError, "burst exceeds"):
            project(packet, "early")
        sample["services"][0]["bytes"] += 1
        with self.assertRaisesRegex(ValueError, "read size balance"):
            project(packet, "center")


    @patch.object(bridge, "validate")
    def test_joint_capacity_and_impossible_reads(self, _):
        packet = projection_fixture()
        packet["scenario"]["network"] = "host"
        sample = packet["guest"]
        sample["services"] = sample["services"][:1]
        job = sample["services"][0]
        job["nfs"] = "limited"
        job["observations"]["nfs_host"] = dict(read_start_ns=1900, read_end_ns=2100)
        job["observations"]["nic"]["end"]["index"] = 5
        a, b = sample["guest"]["network"]["frames"][3:5]
        for f in (a, b):
            f.update(t_us=9001, length=32776 + 54, direction="tx", service="nfs")
        result = project(packet, "late")
        self.assertEqual(result["jobs"][0]["placement"], dict(
            unconstrained=1100, admissible=200, ranges=1, shift_ns=899))
        self.assertEqual(result["frames"][-1]["t_ns"], 1999)
        b["length"] -= 1
        with self.assertRaisesRegex(ValueError, "no common"):
            project(packet, "center")
        b["length"] += 1
        job["observations"]["get"]["end_ns"] = 900
        with self.assertRaisesRegex(ValueError, "no common"):
            project(packet, "early")

    @patch.object(bridge, "validate")
    def test_lower_median_skips_gap(self, _):
        packet = projection_fixture()
        sample = packet["guest"]
        fs = sample["guest"]["network"]["frames"]
        sample["services"][0]["observations"]["get"].update(start_ns=1200, end_ns=1300)
        sample["services"][0]["observations"]["nic"]["end"]["index"] = 5
        fs[3:5] = [dict(f, t_us=9001) for f in fs[1:3]]
        result = project(packet, "center")
        # Either pair can supply the same response. Never select the gap.
        self.assertEqual(result["jobs"][0]["placement"], dict(
            unconstrained=1100, admissible=200, ranges=2, shift_ns=99))
