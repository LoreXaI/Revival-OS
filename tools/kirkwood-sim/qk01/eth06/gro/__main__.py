# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay public extracts, or reduce two bracketed /proc captures."""
import json
import sys
from pathlib import Path
from . import ipv4, proxy, require, snapshot


def replay(root):
    guest = json.loads((root / "arm926.json").read_bytes())
    for test in guest:
        result = ipv4(test["before"], test["after"])
        require(result == test["result"], "guest replay")
        require(result["weighted_ipv4"] == test["wire_ipv4"], "independent frame count")
        require((result["segments_per_ipv4_skb"] > 1) == test["gro"], "guest control")
    hw1 = json.loads((root / "hw1.json").read_bytes())
    for test in hw1:
        require(ipv4(test["before"], test["after"]) == test["result"], "HW1 replay")
    h3 = json.loads((root / "h3.json").read_bytes())
    for test in h3:
        require(proxy(test["flows"]) == test["proxy"], "physical replay")
    require(guest and hw1 and h3, "missing observations")
    return dict(guest=len(guest), hw1=len(hw1), h3_proxy=len(h3), fit=False)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(replay(Path(sys.argv[1]))))
    elif len(sys.argv) == 3:
        print(json.dumps(ipv4(*(snapshot(Path(p).read_text()) for p in sys.argv[1:]))))
    else:
        sys.exit("python -m eth06.gro EVIDENCE_DIR | BEFORE AFTER")
