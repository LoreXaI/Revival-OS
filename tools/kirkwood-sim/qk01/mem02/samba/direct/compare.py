# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare sanitized host runs. Data movement is the sole variable."""
import csv
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def rows(side, name):
    with (Path(side) / name).open() as stream:
        return list(csv.DictReader(stream))


for name in ("host.csv", "host-afalg.csv"):
    old, new = (rows(side, name) for side in ("orig", "trial"))
    require(len(old) == len(new) == 30, name)
    for a, b in zip(old, new):
        n = int(a["message_B"])
        require(int(a.pop("gather_B")) == n, "original")
        gathered = int(b.pop("gather_B"))
        require(a == b, (name, n))
        expected = n if n <= 131072 else 122816 + ((n - 122816) % 122880 if n % 16 else 0)
        require(gathered == expected, (name, n, "copy"))

old, new = (rows(side, "probe.csv") for side in ("orig", "trial"))
require(len(old) == len(new) == 14, "probe")
for a, b in zip(old, new):
    n = int(a["message_B"])
    require(int(a["gather_B"]) == n and a["direct_B"] == a["full_direct"] == "0", "original")
    require(int(b["gather_B"]) + int(b["direct_B"]) == n, "byte sum")
    for col in ("message_B", "payload_mod64", "cbc", "ecb"):
        require(a[col] == b[col], col)
for phase in (1, 56):
    src = {int(row["message_B"]): row for row in new if int(row["payload_mod64"]) == phase}
    require(len(src) == 7, "duplicate")
    parts = [src[8388688]] * 6 + [src[1048656]]
    cols = ("gather_B", "direct_B", "full_direct", "cbc", "ecb")
    totals = [sum(int(r[col]) for r in parts) for col in cols]
    require(totals == [859712, 50521072, 409, 423, 423], "49 MiB")
    print("49 MiB synthetic sum, phase", phase, dict(zip(cols, totals)))
print("PASS host receipts, syscall routing and counters")
