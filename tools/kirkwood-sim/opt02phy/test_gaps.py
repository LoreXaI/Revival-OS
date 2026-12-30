"""Small exhaustive order-statistic controls and counterexamples."""
import itertools
import unittest

import gaps


class Audit(unittest.TestCase):
    def test_exact(self):
        for tape, period in (([5], 8), ([5, 6, 2, 1, 4], 2),
                             ([1]*18 + [3, 5], 10),
                             ([3]*95 + [2, 3, 1, 2, 6], 48),
                             ([3, 4, 2], 1)):
            n = len(tape)
            slots = [i for i in range(n) if (i+1)%period == 0 or i == n-1]
            choices = [range(tape[i]+1) for i in slots]
            by_total = {}
            for paid in itertools.product(*choices):
                residual = tape.copy()
                for i, t in zip(slots, paid):
                    residual[i] -= t
                by_total.setdefault(sum(paid), []).append(sorted(residual))
            for total, traces in by_total.items():
                answer = gaps.bounds(tape, period, total)
                for pct in (95, 99, 100):
                    k = (pct*n + 99)//100 - 1
                    values = [trace[k] for trace in traces]
                    self.assertEqual(answer['p%d_ns' % pct],
                                     [sorted(tape)[k], min(values), max(values)])

    def test_timing(self):
        spans = [3]*264
        spans[7::8] = [14]*33
        s = gaps.bounds(spans, 8, 11*33)
        self.assertEqual((s['marked'], s['above_all_unmarked']), (33, 33))
        self.assertEqual(s['p95_ns'], [14, 3, 7])
        self.assertEqual(s['p100_ns'], [14, 3, 14])
        self.assertRaises(ValueError, gaps.bounds, spans, 8, 14*33 + 1)

    def test_cut(self):
        client = dict(name='abort', bytes=65536, member_sectors=1024)
        diag = dict(socket_B=131072, read_B=262144)
        self.assertEqual(gaps.abort(client, diag), dict(
            member_minus_verified_B=458752, socket_minus_verified_B=65536,
            read_minus_socket_B=131072, member_minus_read_B=262144))
        for bad in (dict(socket_B=0), dict(read_B=1), dict(read_B=600000)):
            self.assertRaises(ValueError, gaps.abort, client, {**diag, **bad})


if __name__ == '__main__':
    unittest.main()
