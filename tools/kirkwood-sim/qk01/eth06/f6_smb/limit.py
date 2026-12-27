# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure post-render delta for an already admitted private D fixture."""
from hashlib import sha256
import re

HEADER = b'[global]\n'
LINE = b'    smb2 max read = 1048576\n'


def read_limit(control, pin, size):
    """Select a recipe from the original immutable bytes, never edit a live file.

    The caller owns authorization, exact listener/peer/path checks, pin of the
    rendered input, hash of the result, fresh connection and negotiated limits.
    """
    if type(size) is not int or size not in (1 << 20, 8 << 20):
        raise ValueError('READ size')
    if type(control) is not bytes or sha256(control).hexdigest() != pin:
        raise ValueError('control identity')
    if (not control.startswith(HEADER) or control.count(HEADER) != 1
            or b'/srv/' in control or b'/run/revival-smb/' in control
            or re.search(rb'(?im)^\s*(?:smb2\s*max|include\s*=)', control)):
        raise ValueError('unexpected template')
    for line in (b'smb ports = 1445', b'server signing = mandatory', b'hosts deny = ALL',
                 b'server smb encrypt = required', b'read only = yes', b'guest ok = no',
                 b'follow symlinks = no', b'wide links = no', b'bind interfaces only = yes'):
        if control.splitlines().count(b'    ' + line) != 1:
            raise ValueError('wrong fixture')
    return control if size == 8 << 20 else control.replace(HEADER, HEADER + LINE, 1)
