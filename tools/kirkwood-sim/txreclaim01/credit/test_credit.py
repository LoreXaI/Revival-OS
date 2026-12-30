# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

if __package__:
    from .credit import CHARGE, PEER, RX, TICK, Socket, limit, passes, witness
else:
    from credit import CHARGE, PEER, RX, TICK, Socket, limit, passes, witness


class Credit(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(limit(16, 1024*100, cap=80), 80)
        self.assertEqual(limit(16, 1024*100, cap=80, pacing=True), 100)
        self.assertEqual(limit(16, 1 << 20, cap=80, factor=1, delay_us=3), 166)
        self.assertFalse(Socket(wmem=100).blocked(100))
        self.assertFalse(Socket(rtx=0).blocked(100))
        self.assertFalse(Socket(rtx=1).blocked(100))
        self.assertFalse(Socket().blocked(100, after_barrier=99))
        self.assertTrue(Socket().blocked(limit(CHARGE)))

    def test_independent_ack(self):
        a = Socket(throttled=True)
        a.rtx -= 1
        self.assertFalse(a.blocked(100))
        self.assertEqual(a.wmem, 2*CHARGE+1)
        self.assertFalse(a.release(CHARGE, pure=True))
        self.assertFalse(a.queued)
        self.assertTrue(a.release(CHARGE))
        self.assertEqual(a.wmem, 2)
        self.assertFalse(a.tasklet(True))
        self.assertTrue(a.deferred)
        self.assertEqual(a.wmem, 1)

    def test_ksoft_and_duplicate(self):
        a = Socket(throttled=True)
        self.assertFalse(a.release(CHARGE, ksoft=True))
        self.assertTrue(a.release(CHARGE, ksoft=True))
        b = Socket(throttled=True)
        self.assertTrue(b.release(CHARGE))
        b.throttled = True
        self.assertFalse(b.release(CHARGE))
        self.assertTrue(b.tasklet())
        self.assertEqual(b.wmem, 1)

    def test_reference_until_handler(self):
        a = Socket(throttled=True)
        self.assertTrue(a.release(CHARGE))
        self.assertFalse(a.tasklet(bound=CHARGE+1))
        self.assertEqual(a.wmem, CHARGE+1)
        self.assertTrue(a.throttled)

    def test_terminal_skb(self):
        # No later DMA or producer. One outstanding data clone, no pending send.
        a = Socket(rtx=1, wmem=1+CHARGE)
        self.assertFalse(a.blocked(0))
        polls = list(passes([None]*74 + ["A"], 75))
        self.assertEqual(polls, [(64, []), (11, ["A"])])
        self.assertFalse(a.release(CHARGE))
        self.assertEqual((a.queued, a.wmem), (False, 1))

    def test_prefix(self):
        t = [None]*74 + ["A"]
        self.assertEqual(list(passes(t, 64)), [(64, []), (0, [])])
        self.assertEqual(list(passes(t, 74, True)), [(74, [])])
        self.assertEqual(list(passes(t, 75)), [(64, []), (11, ["A"])])
        self.assertEqual(list(passes(t, 75, True)), [(75, ["A"])])
        with self.assertRaises(ValueError):
            list(passes(t, 76))

    def test_opportunities(self):
        for p in ("rx", "producer"):
            self.assertIsNone(witness(policy=p)["release_ns"])
        self.assertEqual(witness(policy="timer")["eligible_ns"], TICK+32_000)
        self.assertEqual(witness(policy="producer", producer=64_000)["eligible_ns"], 96_000)
        self.assertEqual(witness(policy="plus16")["eligible_ns"], 0)
        self.assertEqual(witness(94, policy="plus16")["eligible_ns"], 32_000)
        self.assertEqual(witness(ahead=37, policy="plus16")["polls_desc"], [64,48])
        self.assertIsNone(witness(ksoft=True)["eligible_ns"])
        self.assertIsNone(witness(owned=True)["eligible_ns"])
        late = witness(ack=PEER, repoll=RX)
        self.assertEqual((late["eligible_ns"], late["release_ns"]), (PEER, RX))
        self.assertEqual(witness(ack=PEER+RX, task=500_000)["via"], "ack")
        self.assertEqual(witness(ack=PEER+RX)["via"], "tasklet")
