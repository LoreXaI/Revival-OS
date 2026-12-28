"""Small synthetic checks for the serial boundary. No guest or network access."""
import unittest

if __package__:
    from .arm926 import PLAN, WAITS
    from .reduce_guest import windows
else:
    from arm926 import PLAN, WAITS
    from reduce_guest import windows


def trace(plan):
    lines = ['BOOT 6.12.119-arm926-md-lab armv5tejl',
             'EVENT index monotonic_ns cpu_ns user_us system_us nvcsw nivcsw']

    def event(tag, i, ms, cpu):
        lines.append(f'{tag} {i} {ms*1000000} {cpu*1000000} {cpu*1000} 0 0 0')

    t = 0
    for j, arm in enumerate('ABBA'):
        worker = plan['concurrent'] == arm
        lines.append(f'WINDOW {j} {arm} {2 if worker else 0} 0')
        for i in range(16):
            event('request', i, t, i)
            event('begin', i, t+1, 80*i)
            t += 81
            event('produced', i, t, 80*(i+1))
            if 'wait_ns' in plan:
                t += plan['wait_ns'][arm][i] // 1_000_000
                event('wake', i, t, 80*(i+1))
            # The sink precedes return from send. One gap hits the threshold exactly.
            t += 49 if i == 0 and worker else 2
            event('sent', i, t+1, 80*(i+1))
            event('sink', i, t, i+1)
        if worker:
            event('work', 0, t-40, 0)
            event('work', 1, t-20, 20)
            event('work', 2, t+2, 40)
        t += 10
    lines.append('CLOSED')
    return ''.join('SIM07 ' + line + '\r\n' for line in lines)


class GuestTest(unittest.TestCase):
    def test_inclusive_threshold_and_drain(self):
        rows = windows(trace(PLAN), PLAN)
        self.assertEqual([x['pauses'] for x in rows], [0, 1, 1, 0])
        self.assertEqual(rows[1]['work_completed'], 1)
        self.assertEqual(rows[1]['work_drain'], 1)
        self.assertEqual(rows[1]['requests'][-1]['cumulative_work'], 1)

    def test_delay_order(self):
        rows = windows(trace(WAITS), WAITS)
        self.assertEqual([x['pauses'] for x in rows], [0, 4, 4, 0])
        self.assertEqual(len({x['elapsed_ns'] for x in rows}), 1)
        self.assertEqual([r['request'] for r in rows[2]['requests'] if r['pause']],
                         [4, 8, 12, 16])

    def test_reject_incomplete_or_inconsistent(self):
        for old, new in (('SIM07 CLOSED', ''), ('WINDOW 1 B', 'WINDOW 1 A'),
                         ('sink 0 ', 'sink 8 '), ('WINDOW 0 A 0', 'WINDOW 0 A 1'),
                         ('wake 0 161000000', 'wake 0 160999999'),
                         ('produced 0 81000000 80000000', 'produced 0 81000000 79999999')):
            with self.subTest(old=old), self.assertRaises(ValueError):
                windows(trace(WAITS).replace(old, new, 1), WAITS)


if __name__ == '__main__':
    unittest.main()
