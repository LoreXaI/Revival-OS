# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from .first import M, deltas, pair, timing


def reader(ms):
    steps = [x*10**6 for x in ms]
    return dict(ok=True, op="cold", pre_pages=0, close_rc=0, size_B=5120*M,
                offset_B=1024*M, dose_B=M*len(ms), bytes_B=M*len(ms), tail_ns=0,
                request_KiB=128, start_ns=20, last_ns=sum(steps)+20, cpu_ns=100,
                step_ns=steps)


class FirstTests(unittest.TestCase):
    def test_move_delay_without_changing_user_time(self):
        first = timing(reader([410]+[10]*15))
        middle = timing(reader([10]*13+[410, 10, 10]))
        self.assertEqual(first["total_ms"], middle["total_ms"])
        self.assertEqual(first["rest_p99_ms"], 10)
        self.assertEqual(middle["rest_p99_ms"], 410)
        self.assertEqual(middle["peak_mib_1based"], 14)

    def test_start_must_cover_all_steps(self):
        a = reader([425, 10])
        a["start_ns"] += 1
        with self.assertRaises(ValueError):
            timing(a)

    def test_rank_after_first_mib(self):
        a = timing(reader([900, *range(1, 264)]))
        self.assertEqual((a["first_ms"], a["rest_p99_ms"], a["rest_max_ms"]), (900, 261, 263))

    def test_io_counters_and_contrast_sign(self):
        def counters(io):
            rd = [0]*17
            rd[3], rd[9] = io*2, io
            return dict(disk=dict(rd0=rd, md0=rd, rd1=[0]*17), cpu=[0]*5)

        def sample(delay, io):
            return dict(profile="REF", **timing(reader([delay+10, 10])),
                        **deltas(counters(10), counters(io+10), 100))

        last = sample(0, 20)
        blocked = pair([sample(400, 420), last])
        outside = pair([sample(400, 20), last])
        self.assertEqual(blocked["total_ms"], outside["total_ms"])
        self.assertEqual(blocked["rest_ms"], 0)
        self.assertEqual(blocked["rd0_io_ms"], 400)
        self.assertEqual(blocked["rd0_read_ms"], 800)
        self.assertEqual(outside["rd0_io_ms"], 0)
        with self.assertRaises(ValueError):
            pair([dict(last, profile="GROW512"), last])
