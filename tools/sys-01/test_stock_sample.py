# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the original annotated shell fragments in a local directory with fake locks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess as sp
import unittest

import stock_sample as stock


class TestStock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (stock.trial.ROOT / 'buildroot/full-system/revival-storage-health').read_text()
        cls.body = stock.instrument(cls.raw)

    def test_hash_and_shell(self):
        self.assertEqual(stock.trial.digest(self.body.encode()),
                         'fea89de99b67e201a3ec79146d5a393b663603460e8cef27f14069829b0b2277')
        sp.run(['busybox', 'ash', '-n'], text=True, input=self.body, check=True)
        for fd in '89':
            command = 'flock -n ' + fd
            self.assertEqual(self.raw.count(command), self.body.count(command))
        with self.assertRaises(ValueError):
            stock.instrument(self.raw + '\n')

    def check_run(self, expected, lock8=0, lock9=0, stopping=False, evaluator=0, action='thermal'):
        # Exercise only the lock and handoff fragments; no production action or ELF.
        prefix = self.body[self.body.index(stock.TRACE):self.body.index('read -r uptime rest')]
        tail = self.body[self.body.index('exec 8>&- 9>&-'):]
        mocked = ('set -eu\nruntime=. run=. uptime=42 action=' + action + '\n'
                  'exec 8>sample.lock\n'
                  'flock() { case "$2" in 8) return ' + str(lock8) +
                  ';; 9) return ' + str(lock9) + ';; *) exit 99;; esac; }\n'
                  + prefix + tail)
        mocked = mocked.replace('/proc/uptime', './uptime').replace('/run/qks', './qks')
        mocked = mocked.replace(stock.integrated.EVALUATOR, './eval')
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / 'uptime').write_text('42.10 0.00\n')
            if stopping:
                (d / 'stopping').touch()
            if evaluator is not None:
                p = d / 'eval'
                p.write_text('#!/bin/sh\necho "$*" >called\nexit ' + str(evaluator) + '\n')
                p.chmod(0o700)
            result = sp.run(['busybox', 'ash'], cwd=d, capture_output=True, text=True, input=mocked)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
            trace = [s.split(' ', 4) for s in (d / 'qks').read_text().splitlines()]
            self.assertEqual([r[4] for r in trace], ['begin'] + expected)
            self.assertEqual(len({r[2] for r in trace}), 1)
            for tag, time, pid, what, _ in trace:
                self.assertEqual((tag, time, pid.isdigit(), what), ('QKS', '42.10', True, action))
            called = d / 'called'
            if expected[-1].startswith('eval_return'):
                self.assertEqual(called.read_text().splitlines(), ['evaluate'])
            else:
                self.assertFalse(called.exists())

    def test_silent_exits(self):
        for rc in [1, 2, 75]:
            self.check_run(['lock8 ' + str(rc)], lock8=rc, stopping=True)
            self.check_run(['lock9 ' + str(rc)], lock9=rc, action='sample')
        self.check_run(['stopping'], stopping=True, lock9=1)

    def test_handoff(self):
        for rc in [0, 1, 75, None]:
            last = 'no_call' if rc is None else 'eval_return ' + str(rc)
            self.check_run(['admitted', 'published 42', last], evaluator=rc)


if __name__ == '__main__':
    unittest.main()
