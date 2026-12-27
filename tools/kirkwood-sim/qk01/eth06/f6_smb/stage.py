# SPDX-License-Identifier: GPL-3.0-or-later
"""Relocate only the two literal paths for a scratch copy of listener D."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def relocate(raw, old, new):
    require(len(old) == len(new) and raw.count(old) == 1 and new not in raw,
            "non-unique staging path")
    return raw.replace(old, new)


def inspect(path):
    raw = path.read_bytes()
    require(raw.startswith(b'\x7fELF\1\1') and raw[18:20] == b'\x28\x00', "ARM")
    require(b'F6_FAILURE' not in raw and b'aesni' not in raw and
            b'mv-cbc-aes\0' in raw and b'mv-ecb-aes\0' in raw, "provider")
    dyn = subprocess.check_output(['readelf', '-d', path], text=True)
    require(not re.search(r'RPATH|RUNPATH|TEXTREL', dyn) and 'BIND_NOW' in dyn,
            "link flags")
    require(re.findall(r'Shared library: \[(.*?)\]', dyn) == [
        'libgnutls.so.30', 'libnettle.so.8', 'libc.so.6', 'ld-linux.so.3'], "ABI")
    symbols = subprocess.check_output(['readelf', '-Ws', path], text=True)
    require(set(re.findall(r'FUNC +GLOBAL +DEFAULT +\d+ +(\S+)', symbols)) == {
        'smb2_signing_encrypt_pdu@@SAMBA_4.22.11_PRIVATE_SAMBA',
        'gnutls_aead_cipher_encryptv2@@GNUTLS_3_6_10'}, "exports")
    return raw


def stage(name):
    require(name in ('direct120', 'iov120', 'iov132', 'first128'), "profile")
    raw = Path('smbd-original').read_bytes()
    require(digest(raw) == '320d0384a177378d55b8ea92d7e2d2c347fcb43033153ddf467ae0119146c5c6',
            "P4 daemon")
    daemon = relocate(raw, b'/usr/lib/revival/samba-s1/tx.so\0', b'/run/sys01-proof/isolated-tx.so\0')
    require(digest(daemon) == '3f59253ddf403bc37a519322bcd51d3de6faccf709a4aa6a7860977f332db48f',
            "81d daemon")
    path = Path('isolated/smbd')
    if not path.exists():
        with path.open('xb') as f:
            f.write(daemon)
        path.chmod(0o700)
    require(path.read_bytes() == daemon, "daemon drift")
    body = inspect(Path('target', name + '.so'))
    dso = relocate(body, b'/run/revival-smb/s1.csv\0', b'/run/sys01-proof/s1.csv\0')
    if name == 'direct120':
        require(digest(dso) == '1a9a4dcee3c79644c1ce8676482a11849913f1dd3f434aac61b4f32ff5cb6300',
                "81d DSO")
    with Path('isolated', name + '.so').open('xb') as f:
        f.write(dso)


if __name__ == '__main__':
    stage(sys.argv[1])
