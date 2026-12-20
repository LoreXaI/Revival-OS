"""No files from the NAS. Only anonymous synthetic fixtures."""
import json
from pathlib import Path
import tempfile
import unittest

import fault_runner as b1
import memory_model
import reduce_b1
from test_fault_runner import point


def dump(path, obj):
    path.write_text(json.dumps(obj)+"\n")


def lines(path, values):
    path.write_text("".join(json.dumps(item)+"\n" for item in values))


def case(folder, program):
    folder.mkdir()
    raw = []
    order = program["get_offsets_s"]
    schedule = []
    for idx, label in enumerate(["window_start"] + [
            ("get-" if order else "idle-") + f"{i:02d}" for i in range(1, 4)] + ["window_end"]):
        p = b1.parse_point(point(idx), 22, 100, 100*idx+1, 100*idx+2)
        raw.append(dict(p, label=label))
        if idx in (1, 2, 3) and order:
            t = idx*100-50
            schedule.append(dict(slot=idx, decision="submit", planned_ns=t, sent_ns=t, flushed_ns=t+1,
                lateness_ns=0, pull_begin_ns=t+2, pull_end_ns=t+8, first_submit_ns=t+3, first_recv_ns=t+4,
                first_sink_ns=t+5, last_sink_ns=t+6, get_duration_ns=8, max_active_sink_gap_us=1,
                max_read_gap_ns=1, max_contiguous_gap_ns=3, first_read_ns=4, first_contiguous_ns=5,
                out_of_order_count=0, peak_outstanding_bytes=100, credit_blocked_checks=0, verified_ns=t+9,
                local_bytes=16*b1.MIB, digest_match=True, sha256="a"*64, read_lengths={"122880":136, "65536":1}))
    if not program.get("sample_after_get", True):
        raw = [raw[0], raw[-1]]
    lines(folder / "schedule.jsonl", schedule)
    lines(folder / "worker-points.private.jsonl", raw)
    lines(folder / "segments.jsonl", [dict(b1.delta(x, y), through=y["label"]) for x, y in zip(raw, raw[1:])])
    worker = dict(worker_cpu_ns=40_000_000, minor_faults=4, major_faults=0)
    cache = {"nfs-data": dict(page_bytes=4096)}
    dump(folder / "phases.jsonl", dict(status="observed", schedule_met=True, worker_before=raw[0], worker_after=raw[-1],
         worker=worker, nfs=dict(verified=True, delivered_bytes=42), smb_bytes=program["planned_bytes"], nfs_bytes=42,
         cache_before=cache, cache_after=cache))
    dump(folder / "attempt.json", dict(eligible=True, validated_tree_before_and_after=True, worker=worker,
         verified_bytes=program["planned_bytes"], nfs_verified_bytes=42, page_bytes=4096))
    dump(folder / "close.json", dict(first_ns=410, last_ns=420))
    arm = program["provider"]
    actual = "nettle_by_verified_process_configuration" if arm == "software" else "cesa_for_observed_full_size"
    dump(folder / "provider.json", dict(provider_actual=actual if order else None))
    trace = ("encrypt 122960\n"*136+"encrypt 65616\n")*3 if arm == "afalg" and order else ""
    (folder / "trace.txt").write_text(trace)


class TestProjection(unittest.TestCase):
    def test_batch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dump(root / "cleanup.json", dict(verified=True))
            plan = b1.plan("pilot")
            for filename in ("b1-program.json", "run.json"):
                dump(root / filename, dict(plan=plan))
            for idx, program in enumerate(plan, 1):
                case(root / f"case-{idx:02d}", program)
            result = reduce_b1.read_batch(root)
            self.assertEqual([len(x["gets"]) for x in result], [3, 3, 0, 0])
            self.assertTrue(all(x["minor"] == 4 for x in result))
            for key in ("pid", "start", "master"):
                self.assertNotIn(key, result[0]["points"][0])
            (root / "case-02/trace.txt").write_bytes(b"")
            with self.assertRaises(ValueError):
                reduce_b1.read_batch(root)

    def test_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "case-03"
            program = b1.plan("geometry")[2]
            case(root, program)
            result = reduce_b1.timed(root, 3, program)
            self.assertFalse(result["sample_after_get"])
            self.assertEqual(len(result["segments"]), 1)
            self.assertEqual(len(result["gets"]), 3)
            with self.assertRaises(ValueError):
                reduce_b1.timed(root, 3, program | dict(sample_after_get=True))

    def test_geometry(self):
        stock = memory_model.ledger(8*b1.MIB, 8*b1.MIB, 1, False)
        self.assertEqual(stock["gather_bytes"] + stock["scatter_bytes"], 16777376)
        self.assertEqual(stock["peak_logical_vector_bytes_per_call"], 8388736)
        with self.assertRaises(ValueError):
            memory_model.ledger(8*b1.MIB, 8*b1.MIB, 1, True)
        self.assertEqual(memory_model.ledger(120*1024, 4*b1.MIB, 12, True)["message_lengths"],
                         {122960: 408, 16464: 12})


if __name__ == "__main__":
    unittest.main()
