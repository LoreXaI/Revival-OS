"""Owner-entered inventory. Never grants authority over a host."""

import ipaddress
import json
import re
from pathlib import Path
from datetime import datetime, timezone

PROFILE = json.loads(
    (Path(__file__).parents[1] / "profiles/ts419pplus.json").read_text(encoding="utf8")
)


def inventory(model, address, system, version):
    ip = ipaddress.ip_address(address.strip())
    if ip.version != 4 or not any(
        ip in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("LAN_IPV4")
    if system not in ("QTS", "Revival", "RootFS1", "?") or not re.fullmatch(
        r"[A-Za-z0-9._+ -]{0,64}", version
    ):
        raise ValueError("VERSION")
    if not re.fullmatch(r"[A-Za-z0-9._+ -]{1,48}", model.strip()):
        raise ValueError("MODEL")
    return dict(
        model=model.strip(),
        address=str(ip),
        system=system,
        version=version.strip(),
        matched=model.strip() == PROFILE["model"],
        source="manual",
        verified=False,
        recorded=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
