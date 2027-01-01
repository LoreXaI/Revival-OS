#!/usr/bin/env python3
"""Offline certificate rollover on the signed DriveDB 6398 fixture.

Usage: python3 -B test-renewal.py ASSETS OLD_ASC [--other PUBLIC_KEYRING]
The upstream updater is treated only as bytes. No local keychain is accessed.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import time

FP = 'DEC7AE47968B7C875947F2A9EA74AB25721042C5'
OLD_EXP, EXP = 1767186736, 1924991999
PIN = {
    'official.in': '57ab903fbe7bf3ac2df7b2a1438c71db19d45daeef2042e777ccdfc2fb5f7fd9',
    'smartmontools.gpg': '1fe5f33a2b3a0808bfb7d78ad8f71c6b7fe8fe59d20bee5164077384efc407e0',
    'drivedb.h': '5044e5affc3c2241c6fa496a9dbb2c91b82d8fdedca3c06047c3304f3b973471',
    'drivedb.h.raw.asc': 'f01804a72de798de3203d75487ef471a95cdf78dbf4e79c0fa373a2c0e38c96e',
    'old.asc': '8485ced6f9c8ab624f05a4ef9e757613f4365de4c946cdd612c8c13e0487fbdb',
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def extract(raw):
    lines = raw.splitlines()
    begin = b'-----BEGIN PGP PUBLIC KEY BLOCK-----'
    end = b'-----END PGP PUBLIC KEY BLOCK-----'
    require(lines.count(begin) == lines.count(end) == 1, 'single public certificate')
    left, right = lines.index(begin), lines.index(end)
    require(left < right, 'certificate delimiters')
    return b'\n'.join(lines[left:right+1]) + b'\n'


def check(root, assets, old, other):
    home = root / 'gnupg'
    home.mkdir(mode=0o700)
    env = dict(PATH='/usr/bin:/bin', LC_ALL='C', HOME=str(root), GNUPGHOME=str(home))

    def run(argv, data=None, cwd=root):
        return sp.run(argv, cwd=cwd, env=env, input=data or b'', capture_output=True, timeout=15)

    def gpg(*args, data=None):
        result = run(['gpg', '--no-options', '--batch', '--no-tty', '--no-autostart', *args], data)
        result.check_returncode()
        return result.stdout

    def metadata(cert):
        rows = [r.split(':') for r in gpg('--with-colons', '--show-keys', cert).decode().splitlines()]
        pubs = [i for i, row in enumerate(rows) if row[0] == 'pub']
        require(len(pubs) == 1, 'one primary key')
        first, = pubs
        fp = next(r[9] for r in rows[first+1:] if r[0] == 'fpr')
        return fp, int(rows[first][6] or 0)

    for name, digest in PIN.items():
        data = (old if name == 'old.asc' else assets / name).read_bytes()
        require(sha256(data).hexdigest() == digest, f'unexpected fixture {name}')
        (root / name).write_bytes(data)
    cert = extract((root / 'official.in').read_bytes())
    current = root / 'smartmontools.gpg'
    require(gpg('--dearmor', data=cert) == current.read_bytes(), 'embedded certificate')
    expired = root / 'old.gpg'
    expired.write_bytes(gpg('--dearmor', data=(root / 'old.asc').read_bytes()))
    require(metadata(expired) == (FP, OLD_EXP) and metadata(current) == (FP, EXP), 'primary identity')
    require(OLD_EXP < time.time() < EXP, 'fixture outside rollover period')
    foreign = root / 'foreign.gpg'
    foreign.write_bytes(other.read_bytes())
    rows = gpg('--with-colons', '--show-keys', foreign).decode().splitlines()
    different = next(r.split(':')[9] for r in rows if r.startswith('fpr:'))
    require(different != FP, 'negative fixture must have different fingerprint')
    foreign_armor = gpg('--no-default-keyring', '--keyring', foreign, '--armor', '--export', different)
    foreign.write_bytes(gpg('--dearmor', data=foreign_armor))
    require(metadata(foreign)[0] == different, 'foreign public key')

    table = (root / 'drivedb.h').read_bytes()
    sig = (root / 'drivedb.h.raw.asc').read_bytes()
    reports = {}

    def verify(label, ring, payload=table, signature=sig):
        (root / 'payload').write_bytes(payload)
        (root / 'signature').write_bytes(signature)
        p = run(['gpgv', '--homedir', home, '--keyring', ring, '--status-fd', '1',
                 'signature', 'payload'])
        rows = [line.split() for line in p.stdout.decode().splitlines() if line.startswith('[GNUPG:] ')]
        status = [r[1] for r in rows]
        valid = [r[2] for r in rows if r[1] == 'VALIDSIG']
        reports[label] = dict(rc=p.returncode, status=status)
        if label == 'expired':
            require(valid == [FP] and 'EXPKEYSIG' in status and 'KEYEXPIRED' in status
                    and 'GOODSIG' not in status, label)
        elif label in ('official', 'renewed'):
            require(p.returncode == 0 and valid == [FP] and status.count('GOODSIG') == 1
                    and not any(k.startswith(('EXP','REV','KEYEXPIRED')) for k in status), label)
        else:
            require(p.returncode != 0 and not valid and 'GOODSIG' not in status, label)

    verify('official', current)
    verify('expired', expired)
    verify('other', foreign)
    verify('wrong_file', current, table+b'\n')
    verify('short_file', current, table[:len(table)//2])
    verify('short_signature', current, signature=sig[:len(sig)//2])

    source = Path(__file__).with_name('verify-renewal').read_text()
    require('/run/revival-drivedb' in source, 'unexpected helper')
    busybox = shutil.which('busybox')
    require(busybox, 'BusyBox required')
    trials = {}
    applets = root / 'bin'
    applets.mkdir()
    for applet in ('awk', 'date', 'rm', 'mv'):
        (applets / applet).symlink_to(busybox)
    for shell, command in (('host', ['/bin/sh']), ('busybox', [busybox, 'sh'])):
        trials[shell] = {}
        for case, candidate in [('old', (root/'old.asc').read_bytes()), ('other', foreign_armor),
                                ('wrong_file', table), ('short', cert[:len(cert)//2]),
                                ('multiple', cert+foreign_armor), ('current', cert)]:
            work = root / (shell + '-' + case)
            work.mkdir(mode=0o700)
            (work / 'candidate.asc').write_bytes(candidate)
            script = work / 'verify-renewal'
            text = source.replace('/run/revival-drivedb', str(work))
            if shell == 'busybox':
                text = text.replace('export PATH=', f'export PATH={applets}:')
            script.write_text(text)
            p = run([*command, script], cwd=work)
            result = work / 'verified.gpg'
            if case == 'current':
                require(p.returncode == 0 and p.stdout.strip() == str(EXP).encode(), (shell, case, p.stderr))
                require(metadata(result) == (FP, EXP), 'verified identity')
                require(result.read_bytes() == current.read_bytes(), 'binary parity')
                verify('renewed', result)
            else:
                require(p.returncode != 0 and not result.exists(), (shell, case, p.returncode, p.stdout))
            trials[shell][case] = p.returncode
    require(trials['host'] == trials['busybox'], 'applet parity')
    print(json.dumps(dict(fingerprint=FP, old_expiry=OLD_EXP, expiry=EXP, foreign=different,
                          verification=reports, renewal_rc=trials), sort_keys=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets', type=Path)
    parser.add_argument('old', type=Path)
    parser.add_argument('--other', type=Path, default=Path('/usr/share/keyrings/ubuntu-archive-keyring.gpg'))
    args = parser.parse_args()
    with TemporaryDirectory(prefix='smart-renewal-') as tmp:
        check(Path(tmp), args.assets, args.old, args.other)
