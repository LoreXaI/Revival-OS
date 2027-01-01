"""Local GPG fixture with an ephemeral, unrelated signer. No production trust changes."""
import os
from pathlib import Path
import tempfile
import subprocess as sp

source=Path(__file__).with_name('verify-renewal').read_text()
pin='DEC7AE47968B7C875947F2A9EA74AB25721042C5'
with tempfile.TemporaryDirectory() as home:
    home=Path(home)
    opts=dict(cwd=home,env=dict(os.environ,GNUPGHOME=str(home),LC_ALL="C"))
    def gpg(*args, data=b''):
        return sp.check_output(['gpg','--no-options','--batch','--disable-dirmngr',
                                '--no-auto-key-retrieve',*args],input=data,**opts)
    try:
        gpg('--pinentry-mode','loopback','--passphrase','','--quick-generate-key',
            'SMART renewal fixture <fixture@example.invalid>','rsa2048','sign','1d')
        records=[s.split(':') for s in gpg('--with-colons','--list-keys').decode().splitlines()]
        fpr,=[s[9] for s in records if s[0]=='fpr']
        created,=[s[5] for s in records if s[0]=='pub']
        helper=source.replace('/run/revival-drivedb',str(home)).replace(pin,fpr).replace('1546028693',created)
        for revoked in (False,True):
            if revoked:
                blob=(home/'openpgp-revocs.d'/(fpr+'.rev')).read_bytes()
                gpg('--import',data=blob[blob.index(b':-----BEGIN PGP')+1:])
            (home/'candidate.asc').write_bytes(gpg('--armor','--export',fpr))
            rc=sp.run(['busybox','sh','-c',helper],stdout=sp.PIPE,**opts).returncode
            if (rc==0)!= (not revoked) or (home/'verified.gpg').exists()==revoked:
                raise RuntimeError((revoked,rc))
        print('PASS synthetic active to revoked, same test identity, no stale output')
    finally:
        sp.run(['gpgconf','--kill','gpg-agent'],**opts)
