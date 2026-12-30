"""Offline regression. Set H3_ARM and H3_QEMU for the extracted H3 BusyBox."""
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import audit_postboot as audit

# Effective SERVICES after live.audit96 removes the optional rTorrent.
SERVICES = """set -eu
/usr/sbin/revival-raid-read-write cached-status >/dev/null
test "$(cat /run/revival-smb/mode)" = read-write
for svc in smbd nfsd dropbear crond lighttpd; do busybox pidof "$svc" >/dev/null; done
df -Pk /var/lib/revival-state | awk 'NR==2 {print $4}'
busybox du -sk /var/lib/revival-state/system-update | awk '{print $1}'
cat /proc/sys/kernel/random/boot_id
"""
STUBS = r"""
busybox() {
    case "$1" in
        pidof) [ "$2" != "$missing" ] && [ "$2" != minidlnad ] ;;
        du) printf '42 state\n' ;;
        *) exit 99 ;;
    esac
}
df() { printf 'header\na b c 179268\n'; }
cached() { [ "$1" = cached-status ] && [ "$healthy" = yes ]; }
"""
MEDIA = r"""
for name in smbd nfsd dropbear crond lighttpd minidlnad; do
    if busybox pidof "$name" >/dev/null; then printf 'service %s up\n' "$name"; else printf 'service %s stopped\n' "$name"; fi
done
printf 'complete\n'
"""


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for key, value in dict(array_state='clean', sync_action='idle', degraded='0',
                               mode='read-write', boot='fixture').items():
            (self.root/key).write_text(value+'\n')
        self.shell = ['busybox', 'sh']
        if 'H3_ARM' in os.environ:
            base = Path(os.environ['H3_ARM']).resolve()
            self.shell = [os.environ['H3_QEMU'], '-L', str(base), str(base/'busybox'), 'sh']

    def run_shell(self, script, missing='', healthy='yes'):
        text = script.replace('/sys/block/md0/md/', './').replace('/usr/sbin/revival-raid-read-write', 'cached')
        text = text.replace('/run/revival-smb/mode', 'mode').replace('/proc/sys/kernel/random/boot_id', 'boot')
        return subprocess.run(self.shell + ['-s'], input=STUBS+text, cwd=self.root,
                              env=dict(PATH='/usr/bin:/bin', missing=missing, healthy=healthy),
                              text=True, capture_output=True, timeout=5)

    def test_manual_media_off(self):
        self.assertEqual(sha256(SERVICES.encode()).hexdigest(),
                         '9318332234f8877f0ac96c7e6d5f3c6af3e5a9c5ba80ff9ff682cbd1b62ddf0b')
        r = self.run_shell(SERVICES)
        self.assertEqual((r.returncode,r.stdout,r.stderr),(0,'179268\n42\nfixture\n',''))
        r = self.run_shell('set -eu\n'+audit.MD+MEDIA)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(r.stdout.endswith('service minidlnad stopped\ncomplete\n'))
        self.assertEqual(audit.md_detail(r.stdout.splitlines()),
                         dict(array_state='clean',sync_action='idle',degraded=0))

    def test_cached_guard_failure_stops_services(self):
        r = self.run_shell(SERVICES, healthy="no")
        self.assertEqual((r.returncode, r.stdout), (1, ""))

    def test_silent_veto(self):
        for svc in ('smbd','nfsd','dropbear','crond','lighttpd'):
            r = self.run_shell(SERVICES,missing=svc)
            self.assertEqual((r.returncode,r.stderr),(1,''),svc)
        (self.root/'mode').write_text('read-only\n')
        r = self.run_shell(SERVICES)
        self.assertEqual((r.returncode,r.stderr),(1,''))

    def test_old_pipeline_masks_missing_input(self):
        r = self.run_shell(audit.OLD+'\n')
        self.assertEqual((r.returncode,r.stdout,r.stderr),(0,'md \n',''))
        with self.assertRaises(ValueError):
            audit.md_detail(r.stdout.splitlines())

    def test_invalid_or_missing(self):
        f = self.root/'degraded'
        for value in ('','0 1\n','0\n1\n','0\n1','x\n',None):
            if value is None:
                f.unlink()
            else:
                f.write_text(value)
            r = self.run_shell(audit.MD+MEDIA)
            self.assertEqual((r.returncode,r.stdout),(65,''),value)
            self.assertIn('degraded',r.stderr)
        with self.assertRaises(ValueError):
            audit.md_detail(['md clean idle 0']*2)
        with self.assertRaises(ValueError):
            audit.render(b'unknown')

    def test_observe_without_inventing_clean(self):
        (self.root/'array_state').write_text('active-idle\n')
        (self.root/'sync_action').write_text('recover\n')
        (self.root/'degraded').write_text('1\n')
        r = self.run_shell(audit.MD+'\n')
        self.assertEqual(r.stdout,'md active-idle recover 1\n')


if __name__ == '__main__':
    unittest.main()
