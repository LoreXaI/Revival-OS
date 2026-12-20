# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate a single diagnostic READ sequence from B's isolated lab worker."""
import argparse
from pathlib import Path
import json
import re


def require(ok):
    if not ok:
        raise ValueError("unexpected MEM-02 diagnostic record")


def validate(raw):
    messages = []
    ordinary = []
    for line in raw.decode("ascii").splitlines():
        parts = line.split(",")
        require(len(parts) == 15 and all(re.fullmatch(r"0|[1-9][0-9]{0,8}", v)
                                         for v in parts[1:]))
        values = list(map(int, parts[1:]))
        n = values[0]
        src, dst, full, varying = values[-4:]
        if parts[0] == "marvell":
            require(n in (8388688,1048656))
            count = 69 if n == 8388688 else 9
            require(values[:10] == [n,0,count,count,n+64,n+16,122880,n,n,122912])
            require(src < 64 and dst < 64 and varying == 0 and full == count-2)
            messages.append(dict(message_B=n,full=full,src_mod64=src,dst_mod64=dst,
                                 payload_mod64=(src+144)%64))
        else:
            require(parts[0] in ("control","small","shape") and n <= 131072
                    and values[1:] == [0]*13)
        ordinary.append(",".join(parts[:11]))
    require([entry["message_B"] for entry in messages] == [8388688]*6 + [1048656])
    require(raw.endswith(b"\n"))
    return messages, ("\n".join(ordinary)+"\n").encode("ascii")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("trace", type=Path)
    args = cli.parse_args()
    print(json.dumps(validate(args.trace.read_bytes())[0], indent=2))
