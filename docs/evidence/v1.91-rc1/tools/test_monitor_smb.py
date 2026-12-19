"""Offline regression tests. No network or Samba installation needed."""
import hashlib
import json
import subprocess
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

import monitor_smb as m


class TestMonitor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name)/'download'

    def test_command(self):
        argv = m.command('smbclient', 'fixture', 'share', 'auth', 'get smb-data download')
        self.assertEqual(argv, ['smbclient','-s','/dev/null','//fixture/share','-A','auth',
                                '--use-kerberos=off','--client-protection=encrypt',
                                '--option=client min protocol=SMB3_11','-c','get smb-data download'])

    def test_scope(self):
        self.target.touch(mode=0o600)
        def validate(leaf):
            return m.validate('//fixture/share',leaf,self.target,8,2,None)
        self.assertEqual(validate('smb-data'),('fixture','share'))
        for leaf in ('../etc', 'a;b', 'a b', 'a\nb', '..'):
            with self.assertRaises(ValueError):
                validate(leaf)
        self.target.chmod(0o644)
        with self.assertRaises(ValueError):
            validate('smb-data')

    def test_cli_sanitized(self):
        auth = self.target.parent/'fake-auth'
        auth.touch(mode=0o600)
        client = self.target.parent/'fake-client'
        client.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "print(sys.argv)\n"
            "target = sys.argv[-1].split()[-1]\n"
            "open(target,'wb').write(bytes(4))\n")
        client.chmod(0o700)
        argv = [sys.executable, m.__file__, '--client', str(client), '--share',
                '//fixture/private', '--auth', str(auth), '--bytes', '4',
                '--seconds', '2', '--zero']
        run = subprocess.run(argv, capture_output=True, text=True, check=True)
        self.assertNotIn('private', run.stdout)
        self.assertNotIn(str(auth), run.stdout)
        self.assertEqual(run.stderr, '')
        attempt = json.loads(run.stdout)
        self.assertEqual(attempt['status'], 'complete')
        self.assertTrue(attempt['digest_match'])

    def test_metrics(self):
        result = m.metrics([[3,1],[5,2],[10,3],[20,4],[31,5]], 40, 25)
        self.assertEqual(result['first_progress_s'],3)
        self.assertEqual(result['terminal_s'],9)
        self.assertEqual(result['post_exit_s'],25)
        self.assertEqual(result['max_between_progress_s'],11)
        self.assertEqual(result['pauses_over_s'],{'2':3,'5':2,'10':1})
        self.assertEqual(result['per_active_minute']['10'],1.5)
        silent = m.metrics([],30,35)
        self.assertIsNone(silent['first_progress_s'])
        self.assertIsNone(silent['max_between_progress_s'])
        self.assertEqual(silent['terminal_s'],30)

    def simulate(self, code, limit=2, cancel=False, sha=None):
        self.target.unlink(missing_ok=True)
        event = threading.Event()
        if cancel:
            event.set()
        result = m.observe([sys.executable,'-c',f'p={str(self.target)!r}; '+code],self.target,
                           time.monotonic()+limit,event,m.stop_client)
        m.check(result,self.target,4,sha)
        return result

    def test_exits(self):
        self.assertEqual(self.simulate("print('NT_STATUS_IO_TIMEOUT'); exit(1)")['status'],'protocol_timeout')
        self.assertEqual(self.simulate('exit(2)')['status'],'client_error')
        self.assertEqual(self.simulate('import time; time.sleep(5)',cancel=True)['status'],'interrupted')
        self.assertEqual(self.simulate('import time; time.sleep(5)',limit=.1)['status'],'bench_cutoff')

    def test_integrity(self):
        self.assertEqual(self.simulate("open(p,'wb').write(bytes(4))")['status'],'complete')
        self.assertEqual(self.simulate("open(p,'wb').write(bytes(3))")['status'],'short_file')
        self.assertEqual(self.simulate("open(p,'wb').write(b'abcd')")['status'],'integrity_error')
        sha = hashlib.sha256(b'abcd').hexdigest()
        self.assertEqual(self.simulate("open(p,'wb').write(b'abcd')",sha=sha)['status'],'complete')
        self.assertIsNone(self.simulate("open(p,'wb').write(b'abc')",sha=sha)['digest_match'])
        partial = self.simulate("open(p,'wb').write(bytes(2)); print('timeout'); exit(1)")
        self.assertTrue(partial['digest_match'])
        self.assertEqual(partial['status'],'protocol_timeout')


if __name__=='__main__':
    unittest.main()
