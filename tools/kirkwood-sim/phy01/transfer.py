# SPDX-License-Identifier: GPL-3.0-or-later
"""Only transfer the static charge. Keep the 768-byte ARM guest replay intact."""
from hashlib import sha256
from pathlib import Path
import json
import struct
from .freeze import predictions

PUBLIC = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/phy01/v1"
PRIOR = "0f88745b8cc1d4252f5d394413ede8a7217018dd06d171c267a8043eaa0f84cd"
LAYOUT = "80f008ad753c874c655bde77e9d7ee1b91993178804bf36026c17cf7b5fcccb2"


def read(path, pin):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError(path.name)
    return json.loads(raw)


def forecast():
    original = read(PUBLIC/"prior.json", PRIOR)
    layout = read(PUBLIC/"layout96.json", LAYOUT)
    if predictions() != original:
        raise ValueError("base prior changed")
    result = layout["result"]
    binary = bytes.fromhex(result["section"])
    charge = struct.unpack("<15I", binary)[-1]
    if (sha256(binary).hexdigest() != result["binary"] or
            charge != result["bytes"]["tcp_truesize"] or
            result["control"] != layout["inputs"]["net/core/skbuff.o"]):
        raise ValueError("static control")
    cases = []
    for mss, count, payload, old, first in original["tcp"]["mss_N_payload_budget_first"]:
        if (10+count)*mss != payload or old != payload + 3*768 or first != old+2:
            raise ValueError("guest geometry")
        block = payload + 3*charge
        cases.append(dict(mss=mss, blocks=[5,5,count], payload_B=payload,
                          guest_block_B=old, predicted_block_B=block, first_even_B=block+2))
    return dict(schema="phy01-layout-v1", original=PRIOR, layout=LAYOUT, charge_B=charge,
                fit_allowed=False, scope="96. Three charged skbs, same goals and unprocessed ACK. Static, not observed socket state.",
                cases=cases, cold_six_B=cases[0]["payload_B"]+6*charge)


if __name__ == "__main__":
    print(json.dumps(forecast(),sort_keys=True,indent=2))
