"""Receipt of immutable member commands in acceptance order, without host ticks."""
from hashlib import sha256
import json


def receipts(events):
    states = {}
    for e in events:
        m = e["member"]
        if m not in states:
            states[m] = sha256()
        immutable = [e[k] for k in ("member", "id", "op", "sector", "sectors", "fua", "clock", "status")]
        states[m].update((json.dumps(immutable, separators=(",", ":"), allow_nan=False)+"\n").encode())
    return {m:s.hexdigest() for m,s in states.items()}
