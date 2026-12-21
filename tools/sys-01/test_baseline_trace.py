# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from baseline_trace import classify, stock_skip

B = [('begin', [])]
D = B + [('admitted', []), ('disk', ['0']), ('disk', ['1'])]
S = D + [('published',['30']), ('eval_return',['0'])]
R = D + [('submit',['30'])]


class Check(unittest.TestCase):
    def test_silent(self):
        for locks, fd in [([1], 'lock8'), ([0, 1], 'lock9')]:
            outcome = classify(True, B+[(fd, ['1'])], 0, [], False, None)
            self.assertEqual(outcome, stock_skip(locks, []))
        self.assertIsNone(stock_skip([0, 0], []))
        for locks, calls in [([], []), ([1, 0], []), ([0, 1], [0]), ([None], [])]:
            with self.assertRaises(ValueError):
                stock_skip(locks, calls)

    def test_complete(self):
        self.assertEqual(classify(True, S, 0, [0], False, None), 'published_call_rc0')
        self.assertEqual(classify(False, R, 0, [0,0], True, {'input_uptime':30}), 'submit_receipt_rc0')
        self.assertEqual(classify(False, B+[('lock9',['75'])], 75, [0,75], False, None), 'busy_lock9')

    def test_censoring(self):
        for stock in (False, True):
            self.assertEqual(classify(stock, B, None, [], False, None), 'censored')
            with self.assertRaises(ValueError):
                classify(stock, B, 0, [], False, None)

    def test_negative(self):
        for case in [(True, S, 0, [], False, None), (True, S, 0, [1], False, None),
                     (True, S, 75, [0], False, None), (False, R, 0, [0,0], True, None),
                     (False, R, 0, [0,0], True, {'input_uptime':31}),
                     (False, B+[('lock9',['75'])], 75, [75], False, None),
                     (True, S[:2]+S[3:], 0, [0], False, None)]:
            with self.assertRaises(ValueError):
                classify(*case)


if __name__ == '__main__':
    unittest.main()
