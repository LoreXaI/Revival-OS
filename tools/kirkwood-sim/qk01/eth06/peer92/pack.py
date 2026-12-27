# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a self-contained, digest-pinnable loader on stdout. No privileged file input."""
from base64 import b64encode
from pathlib import Path
import sys
import zlib

if __name__ == '__main__':
    source = Path(__file__).with_name('observer.py').read_text()
    raw = Path(sys.argv[1]).read_bytes()
    if not raw.startswith(b'\x7fELF') or len(raw)>262144 or source.count('OBJECT = None')!=1:
        raise ValueError('object')
    print(source.replace('OBJECT = None',f'OBJECT = {b64encode(zlib.compress(raw,9))!r}'),end='')
