# SPDX-License-Identifier: GPL-3.0-or-later
from hashlib import sha256
import unittest

from .limit import read_limit, LINE


CONTROL = b"""[global]
    server signing = mandatory
    smb ports = 1445
    interfaces = 192.0.2.1
    bind interfaces only = yes
    hosts allow = 192.0.2.2
    hosts deny = ALL

[fixture]
    path = /run/sample
    server smb encrypt = required
    read only = yes
    follow symlinks = no
    wide links = no
    guest ok = no
"""
PIN = sha256(CONTROL).hexdigest()


class TestLimit(unittest.TestCase):
    def test_exact(self):
        changed = read_limit(CONTROL, PIN, 1 << 20)
        self.assertEqual(changed.partition(b'\n')[2][:len(LINE)], LINE)
        self.assertEqual(changed.replace(LINE, b''), CONTROL)
        self.assertIs(read_limit(CONTROL, PIN, 8 << 20), CONTROL)

    def test_negative(self):
        for altered in (CONTROL + LINE, CONTROL + b'  SMB2 MAX READ=1\n',
                        CONTROL + b'include=x\n', CONTROL.replace(b'1445', b'445'),
                        CONTROL.replace(b'required', b'if_required'),
                        CONTROL.replace(b'/run/', b'/srv/')):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                read_limit(altered, sha256(altered).hexdigest(), 1 << 20)
        with self.assertRaises(ValueError):
            read_limit(CONTROL + b'\n', PIN, 1 << 20)
        with self.assertRaises(ValueError):
            read_limit(CONTROL, PIN, 2 << 20)


class TestStaging(unittest.TestCase):
    def test_literal_only(self):
        from .stage import relocate
        self.assertEqual(relocate(b'aXb', b'X', b'Y'), b'aYb')
        for raw, old, new in ((b'XX', b'X', b'Y'), (b'XY', b'X', b'Y'),
                              (b'X', b'X', b'YZ'), (b'Z', b'X', b'Y')):
            with self.assertRaises(ValueError):
                relocate(raw, old, new)

    def test_tail_and_headers(self):
        from .check import lot
        for profile in ('iov120', 'iov132', 'first128'):
            row, calls = lot(profile, 1048576+80)
            self.assertEqual(row[8], 0)
            self.assertEqual(calls[1][2], 4)
            self.assertEqual(sum(call[2]==4 for call in calls if call[0]=='op'), 1)
        self.assertEqual(lot('first128', 1048576+81)[0][8], 1)
        self.assertEqual(lot('direct120', 1048576+80)[0][8], 122816)
