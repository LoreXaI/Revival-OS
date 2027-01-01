# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from .ablate import simplify


class SimplifyTest(unittest.TestCase):
    def test_gain_only_in_oracle(self):
        def sample(t):
            return dict(sensitive_p99_ns=t,sensitive_max_ns=500000,
                        horizon_ns=1000000,drops=0)
        ref,win = sample(300000),sample(100000)
        row = dict(x=[[127,0,0],[128,0,0]],scores=[0,0,0],
                   opening={'score':0},request={'score':0},
                   arms=[[ref,ref],[win,ref],[ref,win]])
        plan = dict(actions=[[0,0],[64,0],[128,0]],manual=1,tree={'leaves':[0]})
        result = simplify([row],plan)
        self.assertEqual(result['scores']['phase_oracle']['better'],1)
        self.assertEqual(result['scores']['oracle']['better'],0)
        self.assertEqual(result['gate_phase_disagreements'],1)
        row['scores'][1] = -100
        with self.assertRaises(ValueError):
            simplify([row],plan)
