"""Offline, non-root sandbox. Never call the network, state manager or real scheduler."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess as sp
import sys
import tempfile

assets = Path(sys.argv[1]).resolve()
source = Path(__file__).with_name('smart-admin.c').read_text()
renew=len(sys.argv) in (3,4)
assert renew or len(sys.argv)==2
historic=Path(sys.argv[3]).resolve() if len(sys.argv)==4 else None
if renew:
    assert sys.argv[2]=="--renew"
    source="#define SMART_RENEWAL\n"+source.replace('#include "renewal.h"', Path(__file__).with_name("renewal.h").read_text())
    verifier=Path(__file__).with_name('verify-renewal').read_text()
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    os.chdir(work)
    os.umask(0o077)
    ram, p2 = work / 'ram', work / 'p2'
    store = p2 / 'smart-drivedb'
    p2.mkdir()
    for file in ('drivedb.h', 'drivedb.h.raw.asc', 'smartmontools.gpg', 'smartmontools.gpg.expires'):
        shutil.copyfile(assets / file, work / file)
    table = Path('drivedb.h').read_bytes()
    digest = hashlib.sha256(table).hexdigest()
    Path('maintenance').write_text('#!/bin/sh\n[ ! -e busy ] || exit 75\necho "$@" > call\n')
    Path('smartctl').write_text('''#!/bin/sh
set -eu
[ "$1" = -B ] && [ "$3" = -P ] && [ "$4" = showall ] || exit 1
case ${5-} in
  '') exec /usr/sbin/smartctl "$@" ;;
  REVIVAL_CHECK|REVIVAL_REBUILD) [ ! -e "$5" ] && [ "$(sha256sum "$2" | cut -c1-64)" = "$6" ] ;;
  *) exit 2 ;;
esac
''')
    for f in ('smartctl', 'maintenance'):
        Path(f).chmod(0o700)

    def replace(src, replacement):
        global source
        assert src in source, src
        source = source.replace(src, replacement)

    for original, path in [('/run/revival-drivedb',ram),('/var/lib/revival-state',p2),
                           ('/usr/share/revival/smartmontools.gpg',work/'smartmontools.gpg'),
                           ('/usr/sbin/revival-storage-maintenance',work/'maintenance'),
                           ('/usr/sbin/smartctl',work/'smartctl'),('/usr/sbin/revival-state','/bin/true')]:
        replace('"'+original+'"','"'+str(path)+'"')
    if renew:
        replace('"/usr/libexec/revival/verify-renewal"','"'+str(work/'check')+'"')
        Path('check').write_text(verifier.replace('/run/revival-drivedb',str(ram)))
        Path('check').chmod(0o700)
        if historic:
            assert hashlib.sha256(historic.read_bytes()).hexdigest()=="8485ced6f9c8ab624f05a4ef9e757613f4365de4c946cdd612c8c13e0487fbdb"
            Path('smartmontools.gpg').write_bytes(sp.check_output(['gpg','--batch','--no-options','--dearmor'],input=historic.read_bytes()))
        Path('smartmontools.gpg.expires').write_text('1767186736\n')
        Path('official.in').write_bytes((assets/'official.in').read_bytes())
    replace('geteuid() || argc', 'argc')
    replace('s.st_uid == 0', 's.st_uid == getuid()')
    replace('!s.st_uid', 's.st_uid == getuid()')
    # No live URL is used in this fixture.
    replace('struct payload p = {data, 0, limit};', '''
    if (strstr(url,"update-smart-drivedb")) return load("official.in",data,limit)>0;\n    if (strstr(url,"https:")) return load(strstr(url,".asc") ? "drivedb.h.raw.asc" : "drivedb.h",data,limit)>0;
    return false;
    struct payload p = {data, 0, limit};''')
    Path('sandbox.c').write_text(source)
    sp.run(['cc','-O2','-Wall','-Wextra','-Werror','sandbox.c','-o','sandbox']+
           shlex.split(os.environ.get('SMART_TEST_LIBS','-lcurl -lcrypto')),check=True)

    def run(op, rc=0, error=None):
        p = sp.run(['./sandbox',op],capture_output=True,timeout=10)
        assert p.returncode==rc,(op,p.stdout,p.stderr)
        if p.stdout:
            r = json.loads(p.stdout)
            assert r['ok']==(rc==0) and r.get('error')==error,(op,r)
            return r

    assert run('smart-db')['source']=='builtin'
    run('smart-long-pause')
    assert Path('call').read_text().strip()=='pause smart-long'
    run('smart-short-resume')
    assert Path('call').read_text().strip()=='resume smart-short'
    run('smart-long-resume more',2,'invalid')
    Path('busy').touch()
    run('smart-long-pause',3,'busy')
    lock = os.open(ram,os.O_RDONLY)
    fcntl.flock(lock,fcntl.LOCK_EX)
    run('smart-update',3,'busy')
    os.close(lock)
    run('smart-rollback',3,'no_previous_database')
    Path('drivedb.h').write_bytes(table+b'\n')
    run('smart-update',4,'invalid_signature')
    Path('drivedb.h').write_bytes(table)
    for check,err in [('REVIVAL_CHECK','incompatible_database'),('REVIVAL_REBUILD','rebuild_failed')]:
        Path(check).touch()
        run('smart-update',4,err)
        assert not (ram/'active').exists() and not (store/'state').exists()
        Path(check).unlink()
    r = run('smart-update')
    assert r['sha256']==digest and r['rollback']
    assert (ram/'active').read_text()==digest+'\n'
    assert (ram/(digest+'.h')).read_bytes()==table
    if renew:
        cert=(store/'certificate.asc').read_bytes()
        assert cert.startswith(b'-----BEGIN PGP PUBLIC KEY BLOCK-----')
        if historic:
            Path('official.in').write_bytes(historic.read_bytes())
            run('smart-update',4,'certificate_unavailable')
            assert (store/'certificate.asc').read_bytes()==cert and run('smart-db')==r
        for bad in [b"invalid",cert+cert,cert[:len(cert)//2]]:
            Path('official.in').write_bytes(bad)
            run('smart-update',4,'certificate_unavailable')
            assert (store/'certificate.asc').read_bytes()==cert
            assert run('smart-db')==r
        Path('official.in').write_bytes((assets/'official.in').read_bytes())
    committed = (store/'state').read_bytes()
    assert run('smart-update')==r and (store/'state').read_bytes()==committed
    # Transport, p2 loss and a signed database below the remembered high-water
    # mark must not replace the live RAM generation.
    for missing in ['drivedb.h','drivedb.h.raw.asc'] + (['official.in'] if renew else []):
        f=Path(missing)
        f.rename('unreachable')
        run('smart-update',4,'certificate_unavailable' if missing=='official.in' else 'download_failed')
        assert run('smart-db')==r and (store/'state').read_bytes()==committed
        Path('unreachable').rename(f)
    p2.rename('detached')
    run('smart-update',4,'persistent_state_unavailable')
    assert run('smart-db')==r
    Path('detached').rename(p2)
    assert (store/'state').read_bytes()==committed
    assert run('smart-rollback')['source']=='builtin'
    rolled=(store/'state').read_text().split()
    rolled[-1]=str(int(rolled[-1])+1)
    (store/'state').write_text(' '.join(rolled)+'\n')
    run('smart-update',3,'older_database')
    assert run('smart-db')['source']=='builtin'
    (store/'state').write_bytes(committed)
    run('restore')
    assert run('smart-db')==r
    print('PASS transport unavailable, detached state, signed downgrade refused and restored')

    shutil.rmtree(ram)
    run('restore')
    assert run('smart-db')==r
    assert (ram/'active').stat().st_mode & 0o777 == 0o600
    shutil.rmtree(ram)
    (store/(digest+'.h')).write_bytes(table[:-10])
    run('restore',4,'invalid_signature')
    assert not (ram/'active').exists()
    (store/(digest+'.h')).write_bytes(table)
    (store/'state').write_bytes(committed[:-1])
    run('restore',3,'invalid_state')
    assert not (ram/'active').exists()
    (store/'state').write_bytes(committed)
    run('restore')
    assert run('smart-rollback')['source']=='builtin'
    assert not (ram/'active').exists()
    shutil.rmtree(ram)
    run('restore')
    assert run('smart-db')['source']=='builtin'
    Path('smartmontools.gpg.expires').write_text('1\n')
    if renew:
        run('smart-update',4,'certificate_unavailable')
    else:
        assert not run('smart-db')['available']
        run('smart-update',4,'verification_unavailable')
    assert not (ram/'active').exists()
    print('PASS signed DB, syntax, checks, lock, bad signature, corrupt recovery, idempotency, rollback, schedule')
