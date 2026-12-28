# SPDX-License-Identifier: GPL-3.0-or-later
"""Second independent service batch. Reverse the order within each pair only."""
from unittest.mock import patch
from . import smb_guest as guest

ORDER = "A"+"BAABBAAB"+"A"


def acquire(work, index):
    guest.check(guest.digest(work / "repeat.md") == guest.digest(guest.HERE / "smb_repeat.md"),
                "replication plan")
    with patch.object(guest.plain, "ORDER", ORDER):
        guest.acquire(work, index)
